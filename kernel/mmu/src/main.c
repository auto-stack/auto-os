/* AutoKernel MMU ARM64 Framekernel Phase 2 Main Entry:
 *  - Dynamic 4 KiB physical frame allocator (`palloc`) with zero-leak reclamation proof
 *  - VirtIO-MMIO v2 Block DMA driver reading real standalone ELF64 user binaries from disk
 *  - Strict W^X ELF64 loader (with live RWX rejection negative control!)
 *  - User-space Green-Thread Upcall delivery + shared `kernel/core/` Completion Ring & Async Executor
 *  - Hardware EL0 Data Abort isolation + GICv3 CNTV WFI + capability-gated disk witness persistence */
#include <stdint.h>
#include "uart.h"
#include "gicv3.h"
#include "mmu.h"
#include "smp.h"
#include "virtio_blk.h"
#include "virtio_gpu.h"
#include "virtio_input.h"
#include "palloc.h"
#include "elf64.h"
#include "domain.h"
#include "syscall.h"
#include "linux_personality.h"
#include "autokernel/ak_async.h"

extern const uint8_t __kernel_end[];
extern void ak_dispatch_syscall(ak_domain_t *dom, ak_trap_frame_t *f, int *need_resched);

/* Disk Superblock format at sector 0 (packed by scripts/verify_mmu_arm64.sh) */
#define AK_DISK_MAGIC 0x4B444B41u /* "AKDK" */
#define AK_WITNESS_SECTOR 127u

typedef struct {
    uint32_t magic;
    uint32_t alpha_sector;
    uint32_t alpha_bytes;
    uint32_t rogue_sector;
    uint32_t rogue_bytes;
    uint32_t witness_sector;
    uint32_t hello_sector;
    uint32_t hello_bytes;
    uint32_t posix_sector;
    uint32_t posix_bytes;
    uint32_t pie_sector;
    uint32_t pie_bytes;
} __attribute__((packed)) ak_disk_super_t;

static uint8_t g_elf_buf[65536] __attribute__((aligned(4096)));
static ak_executor_t g_el1_async_exec;
static uint32_t g_el1_telemetry_polls = 0u;
static uint32_t g_wx_rejected = 0u;

static ak_status_t kernel_auto_ipc_filter(ak_hook_ctx_t *ctx, void *user_data)
{
    (void)user_data;
    ctx->fuel_used += 2u;
    if (ctx->arg1 == 999ULL) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
    } else if (ctx->arg1 == 77ULL) {
        ctx->decision = (int32_t)AK_HOOK_OVERRIDE;
        ctx->override_val = 770;
    }
    return AK_OK;
}

static ak_status_t kernel_auto_idle_gate(ak_hook_ctx_t *ctx, void *user_data)
{
    (void)user_data;
    ctx->fuel_used += 1u;
    if (ctx->arg0 < 5000000ULL) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
    }
    return AK_OK;
}

static ak_poll_t el1_telemetry_coro(void *state, ak_waker_t *waker, ak_ns_t now_ns)
{
    (void)state;
    (void)now_ns;
    g_el1_telemetry_polls += 1u;
    if (g_el1_telemetry_polls < 2u) {
        ak_waker_wake(waker);
        return AK_POLL_PENDING;
    }
    return AK_POLL_READY;
}

/* Negative control: verify strict W^X ELF64 loader rejects a crafted PF_W|PF_X ELF with 0 frame leaks */
static void test_elf64_wx_rejection(void)
{
    uint8_t bad_elf[128];
    for (size_t i = 0; i < sizeof(bad_elf); ++i) {
        bad_elf[i] = 0u;
    }
    bad_elf[0] = 0x7fu; bad_elf[1] = 'E'; bad_elf[2] = 'L'; bad_elf[3] = 'F';
    bad_elf[4] = 2u; bad_elf[5] = 1u; /* ELF64 LE */
    *(uint16_t *)(void *)(bad_elf + 16) = 2u;   /* ET_EXEC */
    *(uint16_t *)(void *)(bad_elf + 18) = 183u; /* EM_AARCH64 */
    *(uint64_t *)(void *)(bad_elf + 24) = 0x00400000ULL;
    *(uint64_t *)(void *)(bad_elf + 32) = 64ULL; /* e_phoff */
    *(uint16_t *)(void *)(bad_elf + 54) = 56u;   /* e_phentsize */
    *(uint16_t *)(void *)(bad_elf + 56) = 1u;    /* e_phnum */
    *(uint32_t *)(void *)(bad_elf + 64) = 1u;    /* PT_LOAD */
    *(uint32_t *)(void *)(bad_elf + 68) = 7u;    /* PF_R | PF_W | PF_X (FORBIDDEN!) */
    *(uint64_t *)(void *)(bad_elf + 72) = 0ULL;
    *(uint64_t *)(void *)(bad_elf + 80) = 0x00400000ULL;
    *(uint64_t *)(void *)(bad_elf + 96) = 64ULL;
    *(uint64_t *)(void *)(bad_elf + 104) = 64ULL;

    uint64_t before = palloc_used_pages();
    ak_pagetable_t tmp;
    ak_elf_loaded_t out;
    if (mmu_create_domain_table(&tmp) != AK_OK) {
        kernel_panic("WX_TEST_PT", 0, 0);
    }
    ak_status_t rc = elf64_load_into_domain(&tmp, bad_elf, sizeof(bad_elf), &out);
    mmu_destroy_domain_table(&tmp);
    uint64_t after = palloc_used_pages();
    if (rc == AK_EPERM && before == after) {
        g_wx_rejected = 1u;
    } else {
        kernel_panic("WX_NOT_REJECTED", (uint64_t)(int64_t)rc, after - before);
    }
}

static ak_status_t read_elf_from_disk(uint32_t start_sector, uint32_t byte_len)
{
    if (byte_len == 0u || byte_len > sizeof(g_elf_buf)) {
        return AK_EINVAL;
    }
    uint32_t sectors = (byte_len + AK_BLK_SECTOR_SIZE - 1u) / AK_BLK_SECTOR_SIZE;
    for (uint32_t i = 0; i < sectors; ++i) {
        ak_status_t rc = virtio_blk_read_sector((uint64_t)start_sector + i,
                                                g_elf_buf + i * AK_BLK_SECTOR_SIZE);
        if (rc != AK_OK) {
            return rc;
        }
    }
    return AK_OK;
}

#if CONFIG_LINUX_PERSONALITY
static int str_contains(const char *hay, const char *needle)
{
    if (!*needle) return 1;
    for (size_t i = 0; hay[i]; ++i) {
        size_t j = 0;
        while (needle[j] && hay[i + j] == needle[j]) ++j;
        if (!needle[j]) return 1;
    }
    return 0;
}
#endif

static _Noreturn void finish_and_shutdown(void)
{
    ak_domain_t *alpha = &g_domains[1];
    ak_domain_t *rogue = &g_domains[2];
    uint64_t leaked = palloc_used_pages();

#if CONFIG_LINUX_PERSONALITY
    ak_domain_t *hello = &g_domains[3];
    ak_domain_t *posix = &g_domains[4];
    ak_domain_t *pie   = &g_domains[5];
    int linux_ok = (hello->state == DOM_EXITED && hello->exit_code == 0 &&
                    posix->state == DOM_EXITED && posix->exit_code == 0 &&
                    pie->state == DOM_EXITED && pie->exit_code == 0 &&
                    g_linux_stdout_bytes == 49u &&
                    str_contains(g_linux_stdout_buf, "Hello, world!\n") &&
                    str_contains(g_linux_stdout_buf, "POSIX_PROBE_OK\n") &&
                    str_contains(g_linux_stdout_buf, "PIE_THREAD_FUTEX_OK\n") &&
                    g_linux_mmap_pages == 3u && g_linux_munmap_pages == 3u &&
                    g_linux_wx_denied == 1u && g_linux_pipes_created == 1u &&
                    g_linux_pie_relocs >= 2u && g_linux_clones == 1u &&
                    g_linux_futex_wakes == 1u);
#else
    int linux_ok = 1;
#endif

    int gpu_ok = (!virtio_gpu_is_ready()) || (g_gpu_flushes == 2u && g_input_events_rx >= 1u);
    int smp_ok = (g_smp_cpus_online == 1u) ||
                 (g_smp_cpus_online == 2u && g_smp_ipi_rx >= 1u && g_smp_lock_counter == 128u);

    int ok = (alpha->state == DOM_EXITED && alpha->exit_code == 0) &&
             (rogue->state == DOM_FAULTED &&
              ((rogue->fault_esr >> 26) & 0x3fu) == 0x24u &&
              rogue->fault_far == AK_USER_SECRET_VA) &&
             linux_ok && gpu_ok && smp_ok &&
             (g_faults_contained == 1u) &&
             (g_wx_rejected == 1u) &&
             (g_upcalls_total == 1u) &&
             (g_green_switches_reported == 4u) &&
             (g_blk_reads > 0u && g_blk_writes == 1u) &&
             (leaked == 0u) &&
             (g_timer_irqs >= 1u) &&
             (g_wfi_entries >= 1u) &&
             (g_el1_telemetry_polls == 2u);

    uart_puts(ok ? "AUTOKERNEL_MMU_ARM64_PASS " : "AUTOKERNEL_MMU_ARM64_FAIL ");
    uart_puts("alpha_rc="); uart_put_u64((uint64_t)alpha->exit_code);
    uart_puts(" rogue_ec="); uart_put_hex64((rogue->fault_esr >> 26) & 0x3fu);
    uart_puts(" rogue_far="); uart_put_hex64(rogue->fault_far);
    uart_puts(" faults_contained="); uart_put_u64(g_faults_contained);
    uart_puts(" wx_rejected="); uart_put_u64(g_wx_rejected);
    uart_puts(" upcalls="); uart_put_u64(g_upcalls_total);
    uart_puts(" gt_sw="); uart_put_u64(g_green_switches_reported);
    uart_puts(" blk_r="); uart_put_u64(g_blk_reads);
    uart_puts(" blk_w="); uart_put_u64(g_blk_writes);
    uart_puts(" gpu_flushes="); uart_put_u64(g_gpu_flushes);
    uart_puts(" input_rx="); uart_put_u64(g_input_events_rx);
    uart_puts(" smp_cpus="); uart_put_u64(g_smp_cpus_online);
    uart_puts(" smp_ipi="); uart_put_u64(g_smp_ipi_rx);
    uart_puts(" smp_lock="); uart_put_u64(g_smp_lock_counter);
    uart_puts(" leaked_pages="); uart_put_u64(leaked);
#if CONFIG_LINUX_PERSONALITY
    uart_puts(" linux_pers=1 hello_rc="); uart_put_u64((uint64_t)hello->exit_code);
    uart_puts(" posix_rc="); uart_put_u64((uint64_t)posix->exit_code);
    uart_puts(" pie_rc="); uart_put_u64((uint64_t)pie->exit_code);
    uart_puts(" relocs="); uart_put_u64(g_linux_pie_relocs);
    uart_puts(" clones="); uart_put_u64(g_linux_clones);
    uart_puts(" futex_w="); uart_put_u64(g_linux_futex_wakes);
    uart_puts(" linux_bytes="); uart_put_u64(g_linux_stdout_bytes);
    uart_puts(" mmap="); uart_put_u64(g_linux_mmap_pages);
    uart_puts(" munmap="); uart_put_u64(g_linux_munmap_pages);
    uart_puts(" lwx="); uart_put_u64(g_linux_wx_denied);
    uart_puts(" pipes="); uart_put_u64(g_linux_pipes_created);
    uart_puts(" linux_sys="); uart_put_u64(g_linux_syscalls);
#else
    uart_puts(" linux_pers=0");
#endif
    uart_puts(" syscalls="); uart_put_u64(g_syscalls_handled);
    uart_puts(" switches="); uart_put_u64(g_ctx_switches);
    uart_puts(" timer_irqs="); uart_put_u64(g_timer_irqs);
    uart_puts(" wfi="); uart_put_u64(g_wfi_entries);
    uart_puts(" el1_coro="); uart_put_u64(g_el1_telemetry_polls);
    uart_puts("\n");

    psci_system_off();
}

static ak_trap_frame_t *schedule_next_or_wait(void)
{
    for (;;) {
        ak_ns_t now = arch_time_ns();
        domain_wake_sleepers(now);

        ak_domain_t *next = domain_pick_next();
        if (next != NULL) {
            if (next != g_current_domain) {
                g_ctx_switches += 1u;
                g_current_domain = next;
                mmu_switch_domain(&next->aspace->pt, next->asid);
            }
            /* Deliver pending Completion Ring CQE via EL0 Green-Thread Upcall if registered! */
            domain_try_deliver_upcall(next);
            return next->frame;
        }

        ak_ns_t rem = domain_earliest_deadline(now);
        if (rem == AK_DEADLINE_NONE) {
            finish_and_shutdown();
        }
        arch_timer_arm_ns(rem);
        arch_wfi_until_irq();
    }
}

ak_trap_frame_t *ak_on_el0_sync(ak_trap_frame_t *frame, uint64_t esr, uint64_t far)
{
    ak_domain_t *dom = g_current_domain;
    if (!dom) {
        kernel_panic("NO_CUR_DOM", esr, far);
    }
    dom->frame = frame;

    uint64_t ec = (esr >> 26) & 0x3fu;
    if (ec == 0x15u) {
        int need_resched = 0;
#if CONFIG_LINUX_PERSONALITY
        if (dom->personality == AK_PERS_LINUX) {
            linux_personality_dispatch_syscall(dom, frame, &need_resched);
        } else
#endif
        {
            ak_dispatch_syscall(dom, frame, &need_resched);
        }
        if (!need_resched && dom->state == DOM_READY) {
            domain_try_deliver_upcall(dom);
            return dom->frame;
        }
        return schedule_next_or_wait();
    }

    domain_kill_on_fault(dom, esr, far);
    return schedule_next_or_wait();
}

ak_trap_frame_t *ak_on_irq(ak_trap_frame_t *frame)
{
    uint32_t intid = gicv3_ack_irq();
    if (intid == AK_CNTV_IRQ) {
        arch_timer_disarm();
        g_timer_irqs += 1u;
    } else if (intid == AK_SGI_IPI_IRQ) {
        __atomic_fetch_add(&g_smp_ipi_rx, 1u, __ATOMIC_SEQ_CST);
    }
    if (intid < 1020u) {
        gicv3_eoi_irq(intid);
    }
    if ((frame->spsr_el1 & 0xfu) == 0u && arch_cpu_id() == 0u && g_current_domain != NULL) {
        g_current_domain->frame = frame;
        domain_wake_sleepers(arch_time_ns());
    }
    return frame;
}

void ak_on_el1_sync(ak_trap_frame_t *frame, uint64_t esr, uint64_t far)
{
    (void)frame;
    kernel_panic("EL1_SYNC", esr, far);
}

void ak_on_unhandled(ak_trap_frame_t *frame, uint64_t esr, uint64_t far)
{
    (void)frame;
    kernel_panic("UNHANDLED_VEC", esr, far);
}

void ak_mmu_main(void)
{
    uart_puts("AUTOKERNEL_MMU_ARM64_BOOT phase=2 arch=aarch64 granule=4KiB va=39bit core_abi=v1\n");

    /* 1. Initialize dynamic physical frame allocator over [__kernel_end .. 0x4800_0000) */
    palloc_init((uint64_t)(uintptr_t)__kernel_end, 0x48000000ULL);
    mmu_enable_kernel_base();
    gicv3_init();
    ak_status_t smp_rc = smp_bringup_and_verify();
    if (smp_rc != AK_OK && smp_rc != AK_EAGAIN) {
        kernel_panic("SMP_BRINGUP_FAIL", (uint64_t)(int64_t)smp_rc, g_smp_cpus_online);
    }
    domain_init_all();

    /* 2. Exercise shared kernel/core Stackless Coroutine Executor inside EL1 */
    ak_exec_init(&g_el1_async_exec);
    (void)ak_exec_spawn(&g_el1_async_exec, 16u, el1_telemetry_coro, NULL);
    (void)ak_exec_run(&g_el1_async_exec, arch_time_ns(), 8u);

    /* 3. Install Kernel-Auto programmable policy hooks */
    g_ipc_hook.fn = kernel_auto_ipc_filter;
    g_ipc_hook.default_fuel = 16u;
    g_ipc_hook.enabled = 1u;

    g_idle_hook.fn = kernel_auto_idle_gate;
    g_idle_hook.default_fuel = 16u;
    g_idle_hook.enabled = 1u;

    /* 4. Negative control: W^X ELF64 rejection with zero frame leak */
    test_elf64_wx_rejection();

    /* 5. Probe VirtIO-MMIO v2 Block, GPU, and Input devices */
    if (virtio_blk_init() != AK_OK) {
        kernel_panic("VIRTIO_BLK_INIT", 0, 0);
    }
    (void)virtio_gpu_init();
    (void)virtio_input_init();
    uint8_t sb_sec[AK_BLK_SECTOR_SIZE];
    if (virtio_blk_read_sector(0ULL, sb_sec) != AK_OK) {
        kernel_panic("DISK_SB_READ", 0, 0);
    }
    const ak_disk_super_t *sb = (const ak_disk_super_t *)(const void *)sb_sec;
    if (sb->magic != AK_DISK_MAGIC) {
        kernel_panic("DISK_BAD_MAGIC", sb->magic, 0);
    }

    /* 6. Dynamically load standalone ELF64 binaries off VirtIO-MMIO disk! */
    if (read_elf_from_disk(sb->alpha_sector, sb->alpha_bytes) != AK_OK) {
        kernel_panic("READ_ALPHA_ELF", sb->alpha_sector, sb->alpha_bytes);
    }
    ak_domain_t *alpha = domain_spawn_elf(1u, "alpha", g_elf_buf, sb->alpha_bytes, 1, 0xA070C0DE0001CAFEULL);

    if (read_elf_from_disk(sb->rogue_sector, sb->rogue_bytes) != AK_OK) {
        kernel_panic("READ_ROGUE_ELF", sb->rogue_sector, sb->rogue_bytes);
    }
    ak_domain_t *rogue = domain_spawn_elf(2u, "rogue", g_elf_buf, sb->rogue_bytes, 0, 0ULL);

    if (!alpha || !rogue) {
        kernel_panic("SPAWN_ELF_FAIL", (uint64_t)(uintptr_t)alpha, (uint64_t)(uintptr_t)rogue);
    }

#if CONFIG_LINUX_PERSONALITY
    if (sb->hello_bytes == 0u || read_elf_from_disk(sb->hello_sector, sb->hello_bytes) != AK_OK) {
        kernel_panic("READ_HELLO_ELF", sb->hello_sector, sb->hello_bytes);
    }
    ak_domain_t *hello = linux_personality_spawn_elf(3u, "hello-ac", g_elf_buf, sb->hello_bytes);
    if (!hello) {
        kernel_panic("SPAWN_HELLO_FAIL", sb->hello_bytes, 0);
    }
    if (sb->posix_bytes == 0u || read_elf_from_disk(sb->posix_sector, sb->posix_bytes) != AK_OK) {
        kernel_panic("READ_POSIX_ELF", sb->posix_sector, sb->posix_bytes);
    }
    ak_domain_t *posix = linux_personality_spawn_elf(4u, "posix-probe", g_elf_buf, sb->posix_bytes);
    if (!posix) {
        kernel_panic("SPAWN_POSIX_FAIL", sb->posix_bytes, 0);
    }
    if (sb->pie_bytes == 0u || read_elf_from_disk(sb->pie_sector, sb->pie_bytes) != AK_OK) {
        kernel_panic("READ_PIE_ELF", sb->pie_sector, sb->pie_bytes);
    }
    ak_domain_t *pie = linux_personality_spawn_elf(5u, "pie-probe", g_elf_buf, sb->pie_bytes);
    if (!pie) {
        kernel_panic("SPAWN_PIE_FAIL", sb->pie_bytes, 0);
    }
#endif

    /* 7. Provision capability spaces (alpha gets ring, RO ring, disk, GPU display, and Input caps) */
    ak_cap_t cap_to_rogue = domain_mint_ring_cap(rogue, AK_RIGHT_READ | AK_RIGHT_WRITE | AK_RIGHT_GRANT);
    alpha->cspace[0] = cap_to_rogue;
    alpha->cspace[1] = ak_cap_derive(cap_to_rogue, AK_RIGHT_READ);
    alpha->cspace[2] = domain_mint_disk_cap((uint16_t)sb->witness_sector, AK_RIGHT_READ | AK_RIGHT_WRITE);
    alpha->cspace[3] = ak_cap_make(0u, 1u, AK_OBJ_VMO, 0u, AK_RIGHT_READ | AK_RIGHT_WRITE | AK_RIGHT_CONTROL);
    alpha->cspace[4] = ak_cap_make(0u, 1u, AK_OBJ_IRQ, 0u, AK_RIGHT_READ);
    rogue->cspace[0] = domain_mint_ring_cap(alpha, AK_RIGHT_READ | AK_RIGHT_WRITE);

    /* 8. Switch to Domain 1 and enter EL0! */
    g_current_domain = alpha;
    g_ctx_switches = 1u;
    mmu_switch_domain(&alpha->aspace->pt, alpha->asid);
    uart_puts("[MMU-BOOT] Phase 2 active (SMP + palloc + ELF64 W^X/PIE + VirtIO-Blk/GPU/Input + Upcall + GICv3 WFI) -> EL0!\n");
    ak_enter_frame(alpha->frame);
}
