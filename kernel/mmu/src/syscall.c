/* AutoKernel MMU: EL0 -> EL1 Syscall Dispatch (Capability + Completion Ring + Hooks + WFI). */
#include "syscall.h"
#include "domain.h"
#include "gicv3.h"
#include "uart.h"
#include "autokernel/ak_hook.h"

static int64_t handle_ipc_send(ak_domain_t *caller, uint64_t cidx, uint64_t val0, uint64_t val1)
{
    if (cidx >= AK_MMU_CSPACE_SLOTS) {
        return (int64_t)AK_EINVAL;
    }
    ak_cap_t cap = caller->cspace[cidx];
    if (!ak_cap_is_valid(cap) || cap.kind != (uint8_t)AK_OBJ_RING) {
        return (int64_t)AK_EINVAL;
    }
    if (!ak_cap_has_rights(cap, AK_RIGHT_WRITE)) {
        return (int64_t)AK_EPERM;
    }
    if (cap.slot == 0u || cap.slot >= AK_MMU_MAX_DOMAINS) {
        return (int64_t)AK_EINVAL;
    }
    ak_domain_t *target = &g_domains[cap.slot];
    if (target->state == DOM_UNUSED || target->ring_gen != cap.gen) {
        return (int64_t)AK_EREVOKED;
    }

    /* Consult Kernel-Auto AK_HOOK_IPC_FILTER policy hook with bounded fuel! */
    if (g_ipc_hook.enabled) {
        ak_hook_ctx_t ctx = {
            .point = (uint32_t)AK_HOOK_IPC_FILTER,
            .fuel_budget = g_ipc_hook.default_fuel,
            .arg0 = (uint64_t)caller->id,
            .arg1 = val0,
            .arg2 = (uint64_t)target->id,
        };
        ak_status_t hrc = ak_hook_invoke(&g_ipc_hook, &ctx);
        if (hrc != AK_OK) {
            return (int64_t)hrc;
        }
        if (ctx.decision == (int32_t)AK_HOOK_DENY) {
            return (int64_t)AK_EPERM;
        }
        if (ctx.decision == (int32_t)AK_HOOK_OVERRIDE) {
            val0 = (uint64_t)ctx.override_val;
        }
    }

    ak_cqe_t cqe = {
        .user_tag = (uint32_t)caller->id,
        .status = (int32_t)AK_OK,
        .source_kind = (uint16_t)AK_OBJ_RING,
        .flags = AK_CQE_FLAG_NONE,
        .source_id = caller->id,
        .value0 = val0,
        .value1 = val1,
    };
    return (int64_t)ak_cring_push(&target->cring, &cqe);
}

void ak_dispatch_syscall(ak_domain_t *dom, ak_trap_frame_t *f, int *need_resched)
{
    uint64_t num = f->x[8];
    g_syscalls_handled += 1u;

    switch (num) {
    case AK_SYS_LOG:
        uart_puts("[EL0 ");
        uart_puts(dom->name ? dom->name : "?");
        uart_puts("] tag=");
        uart_put_u64(f->x[0]);
        uart_puts(" v0=");
        uart_put_hex64(f->x[1]);
        uart_puts(" v1=");
        uart_put_hex64(f->x[2]);
        uart_puts("\n");
        f->x[0] = (uint64_t)AK_OK;
        break;

    case AK_SYS_TIME_NS:
        f->x[0] = arch_time_ns();
        break;

    case AK_SYS_SLEEP_NS: {
        ak_ns_t delta_ns = f->x[0];
        if (g_idle_hook.enabled) {
            ak_hook_ctx_t ctx = {
                .point = (uint32_t)AK_HOOK_IDLE_ENTER,
                .fuel_budget = g_idle_hook.default_fuel,
                .arg0 = delta_ns,
                .arg1 = (uint64_t)dom->id,
                .arg2 = arch_time_ns(),
            };
            ak_status_t hrc = ak_hook_invoke(&g_idle_hook, &ctx);
            if (hrc != AK_OK) {
                f->x[0] = (uint64_t)(int64_t)hrc;
                break;
            }
            if (ctx.decision == (int32_t)AK_HOOK_DENY) {
                f->x[0] = (uint64_t)(int64_t)AK_EPERM;
                break;
            }
        }
        dom->wake_deadline_ns = arch_time_ns() + delta_ns;
        dom->state = DOM_SLEEPING;
        f->x[0] = (uint64_t)AK_OK;
        *need_resched = 1;
        break;
    }

    case AK_SYS_IPC_SEND:
        f->x[0] = (uint64_t)handle_ipc_send(dom, f->x[0], f->x[1], f->x[2]);
        break;

    case AK_SYS_RING_POLL: {
        ak_cqe_t cqe;
        ak_status_t rc = ak_cring_pop(&dom->cring, &cqe);
        f->x[0] = (uint64_t)(int64_t)rc;
        if (rc == AK_OK) {
            f->x[1] = (uint64_t)cqe.source_id;
            f->x[2] = cqe.value0;
            f->x[3] = cqe.value1;
        }
        break;
    }

    case AK_SYS_YIELD:
        f->x[0] = (uint64_t)AK_OK;
        *need_resched = 1;
        break;

    case AK_SYS_EXIT:
        dom->exit_code = (int64_t)f->x[0];
        dom->state = DOM_EXITED;
        uart_puts("[MMU-SCHED] Domain ");
        uart_puts(dom->name ? dom->name : "?");
        uart_puts(" exited cleanly rc=");
        uart_put_u64(f->x[0]);
        uart_puts("\n");
        *need_resched = 1;
        break;

    default:
        f->x[0] = (uint64_t)(int64_t)AK_EINVAL;
        break;
    }
}
