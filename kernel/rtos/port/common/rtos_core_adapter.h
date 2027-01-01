/* AutoKernel RTOS <-> Core Unified Adapter.
 *
 * Fuses the existing static AutoOS v2 microkernel (`kernel/rtos/core/kernel_v2.at`)
 * with the shared `kernel/core/` unified primitives:
 *  - Generation-checked `ak_cap_t` handles over static queue/mutex/timer slots
 *  - 64-bit monotonic `ak_ns_t` time & tickless deadline bridge over 16-bit kernel_v2 ticks
 *  - Multi-source Completion Ring (`ak_cring_t`) aggregating multiple k2 queues/timers
 *  - Kernel-Auto programmable policy hooks (`AK_HOOK_IPC_FILTER`, `AK_HOOK_IDLE_ENTER`)
 *  - Unified 32-byte `ak_trace_event_t` ring buffer */
#ifndef AUTOKERNEL_RTOS_CORE_ADAPTER_H
#define AUTOKERNEL_RTOS_CORE_ADAPTER_H

#include "autokernel/ak_types.h"
#include "autokernel/ak_time.h"
#include "autokernel/ak_ring.h"
#include "autokernel/ak_abi.h"
#include "autokernel/ak_hook.h"
#include "kernel_v2.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AK_RTOS_MAX_QUEUES  8u
#define AK_RTOS_TRACE_CAP   32u

typedef struct {
    uint64_t       now_ns;
    uint32_t       tick_ns;           /* Nanoseconds per logical k2 tick (default 1,000,000 ns = 1 ms) */
    uint16_t       queue_gen[AK_RTOS_MAX_QUEUES];
    uint8_t        queue_domain[AK_RTOS_MAX_QUEUES];
    ak_cring_t     cring;             /* Unified multi-source completion ring */
    ak_hook_slot_t ipc_filter_hook;   /* Optional Kernel-Auto IPC filter hook */
    ak_hook_slot_t idle_enter_hook;   /* Optional Kernel-Auto sleep/idle gate hook */
    ak_trace_event_t trace[AK_RTOS_TRACE_CAP];
    uint32_t       trace_head;
    uint32_t       trace_count;
    uint32_t       kernel_faults;
} ak_rtos_adapter_t;

ak_status_t ak_rtos_init(ak_rtos_adapter_t *ad,
                         uint32_t tick_ns,
                         ak_cqe_t *cring_buf,
                         uint32_t cring_cap);

/* Create a k2 queue and mint a generation-tagged capability handle. */
ak_status_t ak_rtos_queue_create(ak_rtos_adapter_t *ad,
                                 uint16_t qid,
                                 int32_t capacity,
                                 uint8_t domain,
                                 uint16_t rights,
                                 ak_cap_t *out_cap);

/* Revoke all existing handles to `qid` by bumping its generation tag. */
ak_status_t ak_rtos_queue_revoke(ak_rtos_adapter_t *ad, uint16_t qid);

/* Send message through capability + optional AK_HOOK_IPC_FILTER policy check. */
ak_status_t ak_rtos_queue_send(ak_rtos_adapter_t *ad,
                               ak_cap_t qcap,
                               int32_t payload,
                               uint32_t from_isr);

/* Drain all pending messages from a capability-checked set of queues into the unified
 * Completion Ring (`ad->cring`), enabling multi-source wait without ad-hoc polling! */
uint32_t    ak_rtos_drain_to_cring(ak_rtos_adapter_t *ad,
                                   int32_t reader_tid,
                                   const ak_cap_t *qcaps,
                                   uint32_t num_qcaps);

/* Advance 64-bit monotonic time and drive tickless `fn_k2_advance` seamlessly across 16-bit wraps. */
ak_status_t ak_rtos_advance_ns(ak_rtos_adapter_t *ad, ak_ns_t delta_ns);

/* Query next tickless deadline in nanoseconds and consult `AK_HOOK_IDLE_ENTER` policy hook.
 * Returns AK_OK if sleep is allowed (writing budget to *out_sleep_ns), or AK_EPERM if hook denied. */
ak_status_t ak_rtos_try_enter_idle(ak_rtos_adapter_t *ad, ak_ns_t *out_sleep_ns);

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_RTOS_CORE_ADAPTER_H */
