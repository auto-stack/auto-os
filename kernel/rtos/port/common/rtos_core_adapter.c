/* AutoKernel RTOS <-> Core Unified Adapter Implementation (strictly freestanding C11). */
#include "rtos_core_adapter.h"

static void ak_rtos_zero(void *ptr, size_t n)
{
    uint8_t *p = (uint8_t *)ptr;
    for (size_t i = 0u; i < n; ++i) {
        p[i] = 0u;
    }
}

static void ak_rtos_trace(ak_rtos_adapter_t *ad, ak_trace_kind_t kind,
                          uint32_t from_id, uint32_t to_id, int32_t status, uint64_t detail)
{
    if (!ad) {
        return;
    }
    ak_trace_event_t *e = &ad->trace[ad->trace_head & (AK_RTOS_TRACE_CAP - 1u)];
    e->timestamp_ns = ad->now_ns;
    e->kind = (uint16_t)kind;
    e->cpu_id = 0u;
    e->from_id = from_id;
    e->to_id = to_id;
    e->status = status;
    e->detail = detail;
    ad->trace_head += 1u;
    if (ad->trace_count < AK_RTOS_TRACE_CAP) {
        ad->trace_count += 1u;
    }
}

static int32_t ak_rtos_chk(ak_rtos_adapter_t *ad, a2x_result r)
{
    if (r.trap != A2X_TRAP_NONE || port_fault != 0u) {
        if (ad) {
            ad->kernel_faults += 1u;
        }
        return (int32_t)AK_EFAULT;
    }
    return r.value;
}

static ak_status_t ak_rtos_validate_qcap(const ak_rtos_adapter_t *ad,
                                         ak_cap_t cap,
                                         uint16_t required_rights)
{
    if (!ad || !ak_cap_is_valid(cap) || cap.kind != (uint8_t)AK_OBJ_QUEUE) {
        return AK_EINVAL;
    }
    if (cap.slot >= AK_RTOS_MAX_QUEUES) {
        return AK_EINVAL;
    }
    if (ad->queue_gen[cap.slot] == 0u || ad->queue_gen[cap.slot] != cap.gen) {
        return AK_EREVOKED;
    }
    if (!ak_cap_has_rights(cap, required_rights)) {
        return AK_EPERM;
    }
    return AK_OK;
}

ak_status_t ak_rtos_init(ak_rtos_adapter_t *ad,
                         uint32_t tick_ns,
                         ak_cqe_t *cring_buf,
                         uint32_t cring_cap)
{
    if (!ad || tick_ns == 0u) {
        return AK_EINVAL;
    }
    ak_rtos_zero(ad, sizeof(*ad));
    ad->tick_ns = tick_ns;
    ak_status_t rc = ak_cring_init(&ad->cring, cring_buf, cring_cap);
    if (rc != AK_OK) {
        return rc;
    }
    port_fault = 0u;
    int32_t r = ak_rtos_chk(ad, fn_k2_reset(0));
    if (r != 0) {
        return (ak_status_t)r;
    }
    return AK_OK;
}

ak_status_t ak_rtos_queue_create(ak_rtos_adapter_t *ad,
                                 uint16_t qid,
                                 int32_t capacity,
                                 uint8_t domain,
                                 uint16_t rights,
                                 ak_cap_t *out_cap)
{
    if (!ad || !out_cap || qid >= AK_RTOS_MAX_QUEUES) {
        return AK_EINVAL;
    }
    int32_t r = ak_rtos_chk(ad, fn_k2_q_init((int32_t)qid, capacity));
    if (r < 0) {
        return (ak_status_t)r;
    }
    uint16_t next_gen = (uint16_t)(ad->queue_gen[qid] + 1u);
    if (next_gen == 0u) {
        next_gen = 1u;
    }
    ad->queue_gen[qid] = next_gen;
    ad->queue_domain[qid] = domain;
    *out_cap = ak_cap_make(qid, next_gen, AK_OBJ_QUEUE, domain, rights);
    return AK_OK;
}

ak_status_t ak_rtos_queue_revoke(ak_rtos_adapter_t *ad, uint16_t qid)
{
    if (!ad || qid >= AK_RTOS_MAX_QUEUES) {
        return AK_EINVAL;
    }
    uint16_t next_gen = (uint16_t)(ad->queue_gen[qid] + 1u);
    if (next_gen == 0u) {
        next_gen = 1u;
    }
    ad->queue_gen[qid] = next_gen;
    return AK_OK;
}

ak_status_t ak_rtos_queue_send(ak_rtos_adapter_t *ad,
                               ak_cap_t qcap,
                               int32_t payload,
                               uint32_t from_isr)
{
    ak_status_t vc = ak_rtos_validate_qcap(ad, qcap, AK_RIGHT_WRITE);
    if (vc != AK_OK) {
        return vc;
    }

    if (ad->ipc_filter_hook.enabled) {
        ak_hook_ctx_t ctx = {
            .point = (uint32_t)AK_HOOK_IPC_FILTER,
            .fuel_budget = ad->ipc_filter_hook.default_fuel,
            .arg0 = (uint64_t)qcap.slot,
            .arg1 = (uint64_t)(uint32_t)payload,
            .arg2 = (uint64_t)from_isr,
        };
        ak_status_t hrc = ak_hook_invoke(&ad->ipc_filter_hook, &ctx);
        ak_rtos_trace(ad, AK_TRACE_HOOK, qcap.domain, qcap.slot, ctx.decision, ctx.fuel_used);
        if (hrc != AK_OK) {
            return hrc;
        }
        if (ctx.decision == (int32_t)AK_HOOK_DENY) {
            return AK_EPERM;
        }
        if (ctx.decision == (int32_t)AK_HOOK_OVERRIDE) {
            payload = (int32_t)ctx.override_val;
        }
    }

    int32_t r = ak_rtos_chk(ad, fn_k2_q_send((int32_t)qcap.slot, payload, from_isr ? 1 : 0));
    ak_rtos_trace(ad, AK_TRACE_IPC_SEND, qcap.domain, qcap.slot, r, (uint64_t)(uint32_t)payload);
    if (r == -1) {
        return AK_EFULL;
    }
    return (r < 0) ? (ak_status_t)r : AK_OK;
}

uint32_t ak_rtos_drain_to_cring(ak_rtos_adapter_t *ad,
                                int32_t reader_tid,
                                const ak_cap_t *qcaps,
                                uint32_t num_qcaps)
{
    if (!ad || !qcaps) {
        return 0u;
    }
    uint32_t pushed = 0u;
    for (uint32_t i = 0u; i < num_qcaps; ++i) {
        if (ak_rtos_validate_qcap(ad, qcaps[i], AK_RIGHT_READ) != AK_OK) {
            continue;
        }
        for (uint32_t guard = 0u; guard < 16u; ++guard) {
            if (ak_cring_is_full(&ad->cring)) {
                return pushed;
            }
            int32_t val = ak_rtos_chk(ad, fn_k2_q_recv(reader_tid, (int32_t)qcaps[i].slot, 0));
            if (val < 0) {
                break;
            }
            ak_cqe_t cqe = {
                .user_tag = (uint32_t)qcaps[i].slot,
                .status = (int32_t)AK_OK,
                .source_kind = (uint16_t)AK_OBJ_QUEUE,
                .flags = AK_CQE_FLAG_NONE,
                .source_id = (uint32_t)qcaps[i].slot,
                .value0 = (uint64_t)(uint32_t)val,
                .value1 = ad->now_ns,
            };
            if (ak_cring_push(&ad->cring, &cqe) == AK_OK) {
                pushed += 1u;
                ak_rtos_trace(ad, AK_TRACE_IPC_RECV, qcaps[i].slot, (uint32_t)reader_tid,
                              0, (uint64_t)(uint32_t)val);
            }
        }
    }
    return pushed;
}

ak_status_t ak_rtos_advance_ns(ak_rtos_adapter_t *ad, ak_ns_t delta_ns)
{
    if (!ad || ad->tick_ns == 0u) {
        return AK_EINVAL;
    }
    uint64_t prev_ticks = ad->now_ns / (uint64_t)ad->tick_ns;
    ad->now_ns += delta_ns;
    uint64_t new_ticks = ad->now_ns / (uint64_t)ad->tick_ns;
    uint64_t rem = new_ticks - prev_ticks;
    while (rem > 0u) {
        uint32_t chunk = (rem > 32767u) ? 32767u : (uint32_t)rem;
        int32_t r = ak_rtos_chk(ad, fn_k2_advance((int32_t)chunk));
        if (r < 0) {
            return (ak_status_t)r;
        }
        rem -= chunk;
    }
    return AK_OK;
}

ak_status_t ak_rtos_try_enter_idle(ak_rtos_adapter_t *ad, ak_ns_t *out_sleep_ns)
{
    if (!ad || !out_sleep_ns) {
        return AK_EINVAL;
    }
    int32_t dl_ticks = ak_rtos_chk(ad, fn_k2_next_deadline());
    if (dl_ticks < 0) {
        *out_sleep_ns = AK_DEADLINE_NONE;
    } else {
        *out_sleep_ns = (ak_ns_t)dl_ticks * (ak_ns_t)ad->tick_ns;
    }

    if (ad->idle_enter_hook.enabled) {
        ak_hook_ctx_t ctx = {
            .point = (uint32_t)AK_HOOK_IDLE_ENTER,
            .fuel_budget = ad->idle_enter_hook.default_fuel,
            .arg0 = *out_sleep_ns,
            .arg1 = ad->now_ns,
            .arg2 = (uint64_t)(dl_ticks < 0 ? 0 : dl_ticks),
        };
        ak_status_t hrc = ak_hook_invoke(&ad->idle_enter_hook, &ctx);
        ak_rtos_trace(ad, AK_TRACE_HOOK, 0u, 0u, ctx.decision, *out_sleep_ns);
        if (hrc != AK_OK) {
            return hrc;
        }
        if (ctx.decision == (int32_t)AK_HOOK_DENY) {
            return AK_EPERM;
        }
        if (ctx.decision == (int32_t)AK_HOOK_OVERRIDE && ctx.override_val >= 0) {
            *out_sleep_ns = (ak_ns_t)ctx.override_val;
        }
    }

    (void)ak_rtos_chk(ad, fn_k2_idle());
    ak_rtos_trace(ad, AK_TRACE_SLEEP, 0u, 0u, AK_OK, *out_sleep_ns);
    return AK_OK;
}
