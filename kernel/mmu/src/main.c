/* AutoKernel MMU ARM64 Framekernel Main Entry, Hooks, Scheduler & Trap Handlers.
 *
 * Links the EXACT SAME shared `kernel/core/` (`ak_ring.c`, `ak_async.c`, `ak_types.h`,
 * `ak_time.h`, `ak_abi.h`, `ak_hook.h`) compiled on ESP32 MCU RTOS! */
#include <stdint.h>
#include "uart.h"
#include "gicv3.h"
#include "mmu.h"
#include "domain.h"
#include "syscall.h"
#include "autokernel/ak_async.h"
#include "autokernel/ak_abi.h"

extern const uint8_t __user_alpha_start[], __user_alpha_end[];
extern const uint8_t __user_rogue_start[], __user_rogue_end[];
extern void ak_dispatch_syscall(ak_domain_t *dom, ak_trap_frame_t *f, int *need_resched);

static ak_executor_t g_el1_async_exec;
static uint32_t g_el1_telemetry_polls = 0u;

/* Kernel-Auto Hook #1: IPC Filter (deny 999, rewrite 77 -> 770, bounded fuel) */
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

/* Kernel-Auto Hook #2: WFI Idle Gate (deny sleep < 5 ms, allow >= 5 ms) */
static ak_status_t kernel_auto_idle_gate(ak_hook_ctx_t *ctx, void *user_data)
{
    (void)user_data;
    ctx->fuel_used += 1u;
    if (ctx->arg0 < 5000000ULL) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
    }
    return AK_OK;
}

/* Shared kernel/core Stackless Coroutine running inside EL1 Framekernel! */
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

static _Noreturn void finish_and_shutdown(void)
{
    ak_domain_t *alpha = &g_domains[1];
    ak_domain_t *rogue = &g_domains[2];

    /* Verify every architectural invariant before reporting PASS */
    int ok = (alpha->state == DOM_EXITED && alpha->exit_code == 0) &&
             (rogue->state == DOM_FAULTED &&
              ((rogue->fault_esr >> 26) & 0x3fu) == 0x24u &&
              rogue->fault_far == AK_USER_SECRET_VA) &&
             (g_faults_contained == 1u) &&
             (g_timer_irqs >= 1u) &&
             (g_wfi_entries >= 1u) &&
             (g_el1_telemetry_polls == 2u);

    uart_puts(ok ? "AUTOKERNEL_MMU_ARM64_PASS " : "AUTOKERNEL_MMU_ARM64_FAIL ");
    uart_puts("alpha_rc="); uart_put_u64((uint64_t)alpha->exit_code);
    uart_puts(" rogue_ec="); uart_put_hex64((rogue->fault_esr >> 26) & 0x3fu);
    uart_puts(" rogue_far="); uart_put_hex64(rogue->fault_far);
    uart_puts(" faults_contained="); uart_put_u64(g_faults_contained);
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
                mmu_switch_domain(&next->pt, next->asid);
            }
            return next->frame;
        }

        /* No domain immediately READY: check if any domain is sleeping on CNTV timer */
        ak_ns_t rem = domain_earliest_deadline(now);
        if (rem == AK_DEADLINE_NONE) {
            /* All domains finished (EXITED or FAULTED) -> report & clean PSCI shutdown! */
            finish_and_shutdown();
        }

        /* Arm real CNTV PPI 27 timer and enter real ARM64 hardware WFI! */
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
        /* SVC instruction from AArch64 EL0 */
        int need_resched = 0;
        ak_dispatch_syscall(dom, frame, &need_resched);
        if (!need_resched && dom->state == DOM_READY) {
            return frame;
        }
        return schedule_next_or_wait();
    }

    /* Hardware fault from EL0 (e.g., EC=0x24 Data Abort on unmapped/kernel memory) */
    domain_kill_on_fault(dom, esr, far);
    return schedule_next_or_wait();
}

ak_trap_frame_t *ak_on_irq(ak_trap_frame_t *frame)
{
    uint32_t intid = gicv3_ack_irq();
    if (intid == AK_CNTV_IRQ) {
        arch_timer_disarm();
        g_timer_irqs += 1u;
    }
    if (intid < 1020u) {
        gicv3_eoi_irq(intid);
    }
    /* If interrupted from EL0 (spsr_el1 M[3:0] == 0), wake sleepers cleanly */
    if ((frame->spsr_el1 & 0xfu) == 0u && g_current_domain != NULL) {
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
    uart_puts("AUTOKERNEL_MMU_ARM64_BOOT arch=aarch64 granule=4KiB va=39bit core_abi=v1\n");

    gicv3_init();
    domain_init_all();

    /* Exercise shared kernel/core Stackless Coroutine Executor inside EL1 */
    ak_exec_init(&g_el1_async_exec);
    (void)ak_exec_spawn(&g_el1_async_exec, 16u, el1_telemetry_coro, NULL);
    (void)ak_exec_run(&g_el1_async_exec, arch_time_ns(), 8u);

    /* Install Kernel-Auto programmable policy hooks (bounded fuel) */
    g_ipc_hook.fn = kernel_auto_ipc_filter;
    g_ipc_hook.default_fuel = 16u;
    g_ipc_hook.enabled = 1u;

    g_idle_hook.fn = kernel_auto_idle_gate;
    g_idle_hook.default_fuel = 16u;
    g_idle_hook.enabled = 1u;

    /* Spawn 2 isolated EL0 Protection Domains */
    size_t alpha_len = (size_t)(__user_alpha_end - __user_alpha_start);
    size_t rogue_len = (size_t)(__user_rogue_end - __user_rogue_start);
    ak_domain_t *alpha = domain_spawn(1u, "alpha", __user_alpha_start, alpha_len, 1, 0xA070C0DE0001CAFEULL);
    ak_domain_t *rogue = domain_spawn(2u, "rogue", __user_rogue_start, rogue_len, 0, 0ULL);
    if (!alpha || !rogue) {
        kernel_panic("SPAWN_FAIL", alpha_len, rogue_len);
    }

    /* Grant capability handles across domains:
     *  alpha.cspace[0] = RW+GRANT cap to rogue's Completion Ring
     *  alpha.cspace[1] = attenuated RO-only cap derived from slot 0 (negative control!)
     *  rogue.cspace[0] = RW cap to alpha's Completion Ring */
    ak_cap_t cap_to_rogue = domain_mint_ring_cap(rogue, AK_RIGHT_READ | AK_RIGHT_WRITE | AK_RIGHT_GRANT);
    alpha->cspace[0] = cap_to_rogue;
    alpha->cspace[1] = ak_cap_derive(cap_to_rogue, AK_RIGHT_READ);
    rogue->cspace[0] = domain_mint_ring_cap(alpha, AK_RIGHT_READ | AK_RIGHT_WRITE);

    /* Enable ARMv8-A 39-bit Hardware MMU with Domain 1's page tables & enter EL0! */
    g_current_domain = alpha;
    g_ctx_switches = 1u;
    mmu_enable(&alpha->pt, alpha->asid);
    uart_puts("[MMU-BOOT] Hardware MMU enabled (TTBR0+ASID, W^X+PXN, GICv3+CNTV ready) -> entering EL0!\n");
    ak_enter_frame(alpha->frame);
}
