/* Standalone EL0 User ELF64 #1 ("alpha.elf"):
 * Loaded dynamically off VirtIO-MMIO disk via real ELF64 loader.
 * Demonstrates:
 *  1. Pure user-space stackful Green-Thread cooperative switching (`gt_switch`, zero syscalls)
 *  2. Kernel-to-user Upcall activation (`AK_SYS_REGISTER_UPCALL` + `AK_SYS_UPCALL_RETURN`)
 *  3. Capability attenuation (RO cap rejected), Kernel-Auto IPC & WFI hooks, capability revocation
 *  4. Capability-gated VirtIO-MMIO disk witness write (`AK_SYS_DISK_WITNESS`) */
#include <stdint.h>
#include "syscall.h"
#include "mmu.h"
#include "autokernel/ak_types.h"

extern void gt_switch(uint64_t **old_sp, uint64_t *new_sp);

static inline int64_t sys3(uint64_t num, uint64_t a0, uint64_t a1, uint64_t a2)
{
    register uint64_t x0 __asm__("x0") = a0;
    register uint64_t x1 __asm__("x1") = a1;
    register uint64_t x2 __asm__("x2") = a2;
    register uint64_t x8 __asm__("x8") = num;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
    return (int64_t)x0;
}

static inline int64_t sys_input_poll(uint64_t cidx, uint64_t *type_out, uint64_t *code_out, uint64_t *val_out)
{
    register uint64_t x0 __asm__("x0") = cidx;
    register uint64_t x1 __asm__("x1") = 0;
    register uint64_t x2 __asm__("x2") = 0;
    register uint64_t x3 __asm__("x3") = 0;
    register uint64_t x8 __asm__("x8") = AK_SYS_INPUT_POLL;
    __asm__ volatile("svc #0" : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3) : "r"(x8) : "memory");
    *type_out = x1;
    *code_out = x2;
    *val_out = x3;
    return (int64_t)x0;
}

/* Global .data / .bss verifying ELF64 PT_LOAD R+W segment mapping & BSS zeroing */
static uint64_t g_data_magic = 0x1122334455667788ULL;
static volatile uint64_t g_upcall_count = 0;
static volatile uint64_t g_upcall_src = 0;
static volatile uint64_t g_upcall_val0 = 0;
static volatile uint64_t g_upcall_val1 = 0;

/* Two lightweight user-space green-thread stacks (pure EL0, zero kernel involvement) */
static uint64_t g_gt_main_sp_val;
static uint64_t *g_gt_main_sp = &g_gt_main_sp_val;
static uint64_t g_gt_worker_stack[128] __attribute__((aligned(16)));
static uint64_t *g_gt_worker_sp = 0;
static volatile uint64_t g_gt_switches = 0;
static volatile uint64_t g_gt_worker_sum = 0;

static void gt_worker_trampoline(void)
{
    /* Green thread B runs purely in EL0, yields twice back to green thread A! */
    g_gt_worker_sum += 100;
    g_gt_switches += 1;
    gt_switch(&g_gt_worker_sp, g_gt_main_sp);

    g_gt_worker_sum += 200;
    g_gt_switches += 1;
    gt_switch(&g_gt_worker_sp, g_gt_main_sp);

    /* Never returns */
    sys3(AK_SYS_EXIT, 90, 0, 0);
}

static void init_green_thread(void)
{
    /* Frame matches gt_switch.S restore layout: 12 regs (96 B), x30 (LR) at [11] */
    uint64_t *top = &g_gt_worker_stack[128];
    top -= 12;
    for (int i = 0; i < 12; ++i) {
        top[i] = 0;
    }
    top[11] = (uint64_t)(uintptr_t)gt_worker_trampoline; /* x30 = entry point */
    g_gt_worker_sp = top;
}

/* Kernel-delivered EL0 Upcall handler (runs on dedicated AK_USER_UPCALL_STK_VA!) */
static void alpha_upcall_handler(uint64_t src_id, uint64_t val0, uint64_t val1, int64_t status)
{
    if (status == (int64_t)AK_OK) {
        g_upcall_count += 1;
        g_upcall_src = src_id;
        g_upcall_val0 = val0;
        g_upcall_val1 = val1;
    }
    sys3(AK_SYS_UPCALL_RETURN, 0, 0, 0);
}

__attribute__((section(".text.entry")))
void _user_start(uint64_t domain_id)
{
    volatile uint64_t *priv = (volatile uint64_t *)AK_USER_DATA_VA;
    volatile uint64_t *secret = (volatile uint64_t *)AK_USER_SECRET_VA;

    /* 1. Verify ELF64 .data/.bss & domain private/secret mappings */
    if (g_data_magic != 0x1122334455667788ULL || g_upcall_count != 0 ||
        *priv != (0xD0000000ULL | domain_id) || *secret != 0xA070C0DE0001CAFEULL) {
        sys3(AK_SYS_EXIT, 11, g_data_magic, 0);
    }

    /* 2. Register EL0 Upcall handler on dedicated Upcall stack */
    if (sys3(AK_SYS_REGISTER_UPCALL,
             (uint64_t)(uintptr_t)alpha_upcall_handler,
             AK_USER_UPCALL_STK_VA + AK_PAGE_SIZE - 16ULL, 0) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 12, 0, 0);
    }

    /* 3. Run pure EL0 Green-Thread switches (main <-> worker, 4 switches, ZERO syscalls!) */
    init_green_thread();
    g_gt_switches += 1;
    gt_switch(&g_gt_main_sp, g_gt_worker_sp);
    if (g_gt_worker_sum != 100) {
        sys3(AK_SYS_EXIT, 13, g_gt_worker_sum, 0);
    }
    g_gt_switches += 1;
    gt_switch(&g_gt_main_sp, g_gt_worker_sp);
    if (g_gt_worker_sum != 300 || g_gt_switches != 4) {
        sys3(AK_SYS_EXIT, 14, g_gt_worker_sum, g_gt_switches);
    }

    /* 4. Capability & Kernel-Auto IPC filter checks */
    if (sys3(AK_SYS_IPC_SEND, 1, 123, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 15, 0, 0);
    }
    if (sys3(AK_SYS_IPC_SEND, 0, 999, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 16, 0, 0);
    }
    if (sys3(AK_SYS_IPC_SEND, 0, 77, 0xBEEF) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 17, 0, 0);
    }
    sys3(AK_SYS_LOG, 1, g_gt_switches, *secret);

    /* 5-6. Wait for rogue.elf (running on CPU 1 in SMP!) to reply 888 via EL0 Upcall */
    for (int tries = 0; tries < 200000 && g_upcall_count == 0; ++tries) {
        sys3(AK_SYS_YIELD, 0, 0, 0);
    }
    if (g_upcall_count != 1 || g_upcall_src != 2 || g_upcall_val0 != 888 || g_upcall_val1 != 770) {
        sys3(AK_SYS_EXIT, 18, g_upcall_count, g_upcall_val0);
    }

    /* 7. Confirm rogue's capability is revoked upon its hardware EL0 fault on CPU 1 */
    int64_t rev_rc = (int64_t)AK_OK;
    for (int tries = 0; tries < 200000; ++tries) {
        rev_rc = sys3(AK_SYS_IPC_SEND, 0, 55, 0);
        if (rev_rc == (int64_t)AK_EREVOKED) {
            break;
        }
        sys3(AK_SYS_YIELD, 0, 0, 0);
    }
    if (rev_rc != (int64_t)AK_EREVOKED) {
        sys3(AK_SYS_EXIT, 19, (uint64_t)rev_rc, 0);
    }

    /* 8. Kernel-Auto WFI sleep gate: 1 ms denied, 15 ms allowed (real CNTV + WFI) */
    if (sys3(AK_SYS_SLEEP_NS, 1000000ULL, 0, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 20, 0, 0);
    }
    uint64_t t0 = (uint64_t)sys3(AK_SYS_TIME_NS, 0, 0, 0);
    if (sys3(AK_SYS_SLEEP_NS, 15000000ULL, 0, 0) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 21, 0, 0);
    }
    uint64_t t1 = (uint64_t)sys3(AK_SYS_TIME_NS, 0, 0, 0);
    if (t1 <= t0) {
        sys3(AK_SYS_EXIT, 22, 0, 0);
    }

    /* 9. Interactive VirtIO-GPU 2D + VirtIO-Input loop (when GPU is present) */
    if (sys3(AK_SYS_FB_PRESENT, 3, 0x102030ULL, 0x2060E0ULL) == (int64_t)AK_OK) {
        /* Wait via WFI ticks for real QMP-injected KEY_SPACE (EV_KEY=1, code=57, val=1) */
        int got_space = 0;
        for (int tries = 0; tries < 400 && !got_space; ++tries) {
            uint64_t etype = 0, ecode = 0, eval = 0;
            while (sys_input_poll(4, &etype, &ecode, &eval) == (int64_t)AK_OK) {
                if (etype == 1ULL && ecode == 57ULL && eval == 1ULL) {
                    got_space = 1;
                    break;
                }
            }
            if (!got_space) {
                (void)sys3(AK_SYS_SLEEP_NS, 10000000ULL, 0, 0); /* 10 ms real WFI sleep */
            }
        }
        if (!got_space) {
            sys3(AK_SYS_EXIT, 25, 0, 0);
        }
        /* Redraw center card bright green (#20E060) in response to real KEY_SPACE! */
        if (sys3(AK_SYS_FB_PRESENT, 3, 0x102030ULL, 0x20E060ULL) != (int64_t)AK_OK) {
            sys3(AK_SYS_EXIT, 26, 0, 0);
        }
        /* Allow QMP verifier to capture Frame 2 screendump cleanly before exit */
        (void)sys3(AK_SYS_SLEEP_NS, 80000000ULL, 0, 0);
    }

    /* 10. Write persistence witness to VirtIO-MMIO disk via disk capability (cspace[2]) */
    if (sys3(AK_SYS_DISK_WITNESS, 2, g_gt_switches, g_upcall_val0) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 23, 0, 0);
    }

    if (*secret != 0xA070C0DE0001CAFEULL) {
        sys3(AK_SYS_EXIT, 24, 0, 0);
    }
    sys3(AK_SYS_LOG, 2, g_upcall_val0, t1 - t0);
    sys3(AK_SYS_EXIT, 0, 0, 0);
}
