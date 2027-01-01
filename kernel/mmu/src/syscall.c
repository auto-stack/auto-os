/* AutoKernel MMU: EL0 -> EL1 Syscall Dispatch (Caps + Completion Ring + Upcall + VirtIO Disk). */
#include "syscall.h"
#include "domain.h"
#include "gicv3.h"
#include "virtio_blk.h"
#include "virtio_gpu.h"
#include "virtio_input.h"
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

    if (g_ipc_hook.enabled) {
        ak_hook_ctx_t ctx = {
            .point = (uint32_t)AK_HOOK_IPC_FILTER,
            .fuel_budget = g_ipc_hook.default_fuel,
            .arg0 = (uint64_t)caller->id,
            .arg1 = val0,
            .arg2 = (uint64_t)cap.slot,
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

    ak_spin_lock(&g_sched_lock);
    ak_domain_t *target = &g_domains[cap.slot];
    if (target->state == DOM_UNUSED || target->ring_gen != cap.gen) {
        ak_spin_unlock(&g_sched_lock);
        return (int64_t)AK_EREVOKED;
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
    ak_status_t rc = ak_cring_push(&target->cring, &cqe);
    uint32_t peer = arch_cpu_id() ^ 1u;
    ak_spin_unlock(&g_sched_lock);
    if (rc == AK_OK) {
        smp_wake_peer(peer);
    }
    return (int64_t)rc;
}

static int64_t handle_disk_witness(ak_domain_t *caller, uint64_t cidx, uint64_t gt_sw, uint64_t upcall_val)
{
    if (cidx >= AK_MMU_CSPACE_SLOTS) {
        return (int64_t)AK_EINVAL;
    }
    ak_cap_t cap = caller->cspace[cidx];
    if (!ak_cap_is_valid(cap) || cap.kind != (uint8_t)AK_OBJ_VMO) {
        return (int64_t)AK_EPERM;
    }
    if (!ak_cap_has_rights(cap, AK_RIGHT_WRITE)) {
        return (int64_t)AK_EPERM;
    }

    uint8_t sec[AK_BLK_SECTOR_SIZE];
    for (size_t i = 0; i < AK_BLK_SECTOR_SIZE; ++i) {
        sec[i] = 0u;
    }
    static const char TAG[] = "AUTOKERNEL_MMU_P2_DISK_OK";
    for (size_t i = 0; TAG[i] != '\0'; ++i) {
        sec[i] = (uint8_t)TAG[i];
    }
    /* Encode structured telemetry into bytes [32..63] */
    uint64_t *words = (uint64_t *)(void *)(sec + 32);
    words[0] = (uint64_t)caller->id;
    words[1] = gt_sw;
    words[2] = upcall_val;
    words[3] = 0xA070C0DE20270002ULL;

    g_green_switches_reported = gt_sw;

    ak_status_t rc = virtio_blk_write_sector((uint64_t)cap.slot, sec);
    if (rc != AK_OK) {
        return (int64_t)rc;
    }
    (void)virtio_blk_flush();
    return (int64_t)AK_OK;
}

void ak_dispatch_syscall(ak_domain_t *dom, ak_trap_frame_t *f, int *need_resched)
{
    uint64_t num = f->x[8];
    uint32_t cpu = arch_cpu_id();
    __atomic_fetch_add(&g_syscalls_handled, 1u, __ATOMIC_RELAXED);
    if (cpu == 1u) {
        __atomic_fetch_add(&g_smp_cpu1_syscalls, 1u, __ATOMIC_RELAXED);
    }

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
        ak_spin_lock(&g_sched_lock);
        dom->wake_deadline_ns = arch_time_ns() + delta_ns;
        dom->state = DOM_SLEEPING;
        ak_spin_unlock(&g_sched_lock);
        f->x[0] = (uint64_t)AK_OK;
        *need_resched = 1;
        break;
    }

    case AK_SYS_IPC_SEND:
        f->x[0] = (uint64_t)handle_ipc_send(dom, f->x[0], f->x[1], f->x[2]);
        break;

    case AK_SYS_RING_POLL: {
        ak_cqe_t cqe;
        ak_spin_lock(&g_sched_lock);
        ak_status_t rc = ak_cring_pop(&dom->cring, &cqe);
        ak_spin_unlock(&g_sched_lock);
        f->x[0] = (uint64_t)(int64_t)rc;
        if (rc == AK_OK) {
            f->x[1] = (uint64_t)cqe.source_id;
            f->x[2] = cqe.value0;
            f->x[3] = cqe.value1;
        }
        break;
    }

    case AK_SYS_YIELD:
        ak_spin_lock(&g_sched_lock);
        if (dom->state == DOM_RUNNING) {
            dom->state = DOM_READY;
        }
        ak_spin_unlock(&g_sched_lock);
        f->x[0] = (uint64_t)AK_OK;
        *need_resched = 1;
        break;

    case AK_SYS_EXIT:
        ak_spin_lock(&g_sched_lock);
        dom->exit_code = (int64_t)f->x[0];
        dom->state = DOM_EXITED;
        uart_puts("[MMU-SCHED] cpu="); uart_put_u64(cpu);
        uart_puts(" Domain "); uart_puts(dom->name ? dom->name : "?");
        uart_puts(" exited cleanly rc="); uart_put_u64(f->x[0]);
        uart_puts("\n");
        domain_reclaim_locked(dom, cpu);
        ak_spin_unlock(&g_sched_lock);
        smp_wake_peer(cpu ^ 1u);
        *need_resched = 1;
        break;

    case AK_SYS_REGISTER_UPCALL:
        if (f->x[0] == 0ULL || f->x[1] == 0ULL || (f->x[1] & 15ULL) != 0ULL) {
            f->x[0] = (uint64_t)(int64_t)AK_EINVAL;
        } else {
            dom->upcall_entry_va = f->x[0];
            dom->upcall_stack_top = f->x[1];
            f->x[0] = (uint64_t)AK_OK;
        }
        break;

    case AK_SYS_UPCALL_RETURN:
        if (!dom->in_upcall) {
            f->x[0] = (uint64_t)(int64_t)AK_EINVAL;
        } else {
            *dom->frame = dom->saved_frame;
            dom->in_upcall = 0u;
        }
        break;

    case AK_SYS_DISK_WITNESS:
        f->x[0] = (uint64_t)handle_disk_witness(dom, f->x[0], f->x[1], f->x[2]);
        break;

    case AK_SYS_FB_PRESENT: {
        uint64_t cidx = f->x[0];
        if (cidx >= AK_MMU_CSPACE_SLOTS) {
            f->x[0] = (uint64_t)(int64_t)AK_EINVAL;
            break;
        }
        ak_cap_t cap = dom->cspace[cidx];
        if (!ak_cap_is_valid(cap) || cap.kind != (uint8_t)AK_OBJ_VMO ||
            !ak_cap_has_rights(cap, AK_RIGHT_WRITE | AK_RIGHT_CONTROL)) {
            f->x[0] = (uint64_t)(int64_t)AK_EPERM;
            break;
        }
        ak_status_t rc = virtio_gpu_present_scene((uint32_t)f->x[1], (uint32_t)f->x[2]);
        if (rc == AK_OK) {
            uart_puts("[GPU-FRAME] seq=");
            uart_put_u64(g_gpu_flushes);
            uart_puts(" ready\n");
        }
        f->x[0] = (uint64_t)(int64_t)rc;
        break;
    }

    case AK_SYS_INPUT_POLL: {
        uint64_t cidx = f->x[0];
        if (cidx >= AK_MMU_CSPACE_SLOTS) {
            f->x[0] = (uint64_t)(int64_t)AK_EINVAL;
            break;
        }
        ak_cap_t cap = dom->cspace[cidx];
        if (!ak_cap_is_valid(cap) || cap.kind != (uint8_t)AK_OBJ_IRQ ||
            !ak_cap_has_rights(cap, AK_RIGHT_READ)) {
            f->x[0] = (uint64_t)(int64_t)AK_EPERM;
            break;
        }
        ak_input_event_t ev;
        if (virtio_input_poll(&ev)) {
            f->x[0] = (uint64_t)AK_OK;
            f->x[1] = (uint64_t)ev.type;
            f->x[2] = (uint64_t)ev.code;
            f->x[3] = (uint64_t)ev.value;
        } else {
            f->x[0] = (uint64_t)(int64_t)AK_EAGAIN;
        }
        break;
    }

    default:
        f->x[0] = (uint64_t)(int64_t)AK_EINVAL;
        break;
    }
}
