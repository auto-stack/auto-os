/* AutoKernel Core: Kernel-Auto Programmable Policy Hook Interface.
 *
 * Foundation for Goal 4 (beyond eBPF): safe, bounded-fuel, zero-heap policy hooks
 * compiled from restricted Auto (via a2c on MCU or verified native code on MMU).
 * Every hook executes under an explicit fuel budget and returns a structured decision. */
#ifndef AUTOKERNEL_AK_HOOK_H
#define AUTOKERNEL_AK_HOOK_H

#include "ak_types.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    AK_HOOK_SCHED_PICK  = 1, /* Override/filter next runnable task selection */
    AK_HOOK_IDLE_ENTER  = 2, /* Gate Light-sleep / Deep-sleep / WFI entry */
    AK_HOOK_CAP_CHECK   = 3, /* ACS capability & sandbox policy enforcement */
    AK_HOOK_IPC_FILTER  = 4, /* Inspect/rate-limit IPC or cross-core RPC */
    AK_HOOK_TIMER_TICK  = 5  /* Custom telemetry / watchdog / energy accounting */
} ak_hook_point_t;

typedef enum {
    AK_HOOK_ALLOW    = 0, /* Proceed with default kernel action */
    AK_HOOK_DENY     = 1, /* Reject operation with AK_EPERM / skip sleep */
    AK_HOOK_OVERRIDE = 2  /* Use ctx->override_val instead of default decision */
} ak_hook_decision_t;

/* 48-byte fixed hook context shared across MCU C11 and MMU Rust. */
typedef struct {
    uint32_t point;        /* ak_hook_point_t */
    uint32_t fuel_budget;  /* Maximum bounded steps allowed for this invocation */
    uint32_t fuel_used;    /* Steps charged by hook implementation */
    int32_t  decision;     /* ak_hook_decision_t (output) */
    int64_t  override_val; /* Optional override return value when AK_HOOK_OVERRIDE */
    uint64_t arg0;         /* Point-specific input (e.g., tid / next_deadline / cap) */
    uint64_t arg1;         /* Point-specific input (e.g., prio / opcode / domain) */
    uint64_t arg2;         /* Point-specific input (e.g., timestamp / queue depth) */
} ak_hook_ctx_t;

_Static_assert(sizeof(ak_hook_ctx_t) == 48, "ak_hook_ctx_t must be 48 bytes");

typedef ak_status_t (*ak_hook_fn)(ak_hook_ctx_t *ctx, void *user_data);

typedef struct {
    ak_hook_fn fn;
    void      *user_data;
    uint32_t   default_fuel;
    uint8_t    enabled;
    uint8_t    reserved[3];
} ak_hook_slot_t;

static inline ak_status_t ak_hook_invoke(const ak_hook_slot_t *slot, ak_hook_ctx_t *ctx)
{
    if (!ctx) {
        return AK_EINVAL;
    }
    ctx->decision = (int32_t)AK_HOOK_ALLOW;
    ctx->fuel_used = 0u;
    if (!slot || !slot->enabled || !slot->fn) {
        return AK_OK;
    }
    if (ctx->fuel_budget == 0u) {
        ctx->fuel_budget = slot->default_fuel;
    }
    ak_status_t rc = slot->fn(ctx, slot->user_data);
    if (ctx->fuel_budget > 0u && ctx->fuel_used > ctx->fuel_budget) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
        return AK_EFAULT;
    }
    return rc;
}

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_AK_HOOK_H */
