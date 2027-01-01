/* Host Unit Test: Proves AutoOS v2 Microkernel (`kernel_v2.at`) fuses cleanly
 * with `kernel/core/` (Capability Handles, Multi-Source Completion Ring,
 * 64-bit Tickless Time Bridge, and Kernel-Auto Programmable Policy Hooks). */
#include <stdio.h>
#include <stdlib.h>

#include "rtos_core_adapter.h"

static volatile int32_t g_foreign_fault = 0;
void ace_foreign_fail(int32_t status) { g_foreign_fault = status ? status : -99; }

#define CHECK(cond, msg) do { \
    if (!(cond)) { \
        fprintf(stderr, "RTOS_UNIFIED FAIL line=%d: %s\n", __LINE__, msg); \
        exit(1); \
    } \
} while (0)

static ak_status_t ipc_block_999(ak_hook_ctx_t *ctx, void *user_data)
{
    (void)user_data;
    ctx->fuel_used += 1u;
    if (ctx->arg1 == 999u) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
    } else if (ctx->arg1 == 77u) {
        ctx->decision = (int32_t)AK_HOOK_OVERRIDE;
        ctx->override_val = 770;
    }
    return AK_OK;
}

static ak_status_t sleep_min_5ms(ak_hook_ctx_t *ctx, void *user_data)
{
    (void)user_data;
    ctx->fuel_used += 1u;
    if (ctx->arg0 < 5000000ULL) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
    }
    return AK_OK;
}

int main(void)
{
    ak_rtos_adapter_t ad;
    ak_cqe_t cbuf[16];
    /* 1 tick = 1 ms (1,000,000 ns) */
    CHECK(ak_rtos_init(&ad, 1000000u, cbuf, 16u) == AK_OK, "adapter init");
    CHECK(fn_k2_task_create(1, 10).value == 1, "create reader task 1");

    /* 1. Mint capability handles for two queues (Sensor Q0 + Heartbeat Q1) */
    ak_cap_t q_sensor, q_hb;
    CHECK(ak_rtos_queue_create(&ad, 0, 8, 1, AK_RIGHT_READ | AK_RIGHT_WRITE | AK_RIGHT_GRANT, &q_sensor) == AK_OK,
          "create sensor qcap");
    CHECK(ak_rtos_queue_create(&ad, 1, 8, 1, AK_RIGHT_READ | AK_RIGHT_WRITE, &q_hb) == AK_OK,
          "create heartbeat qcap");

    /* Derive read-only handle: write MUST be denied with AK_EPERM! */
    ak_cap_t q_sensor_ro = ak_cap_derive(q_sensor, AK_RIGHT_READ);
    CHECK(ak_rtos_queue_send(&ad, q_sensor_ro, 123, 0) == AK_EPERM, "read-only cap blocks send");

    /* 2. Install Kernel-Auto IPC filter hook: deny 999, rewrite 77 -> 770 */
    ad.ipc_filter_hook.fn = ipc_block_999;
    ad.ipc_filter_hook.default_fuel = 8u;
    ad.ipc_filter_hook.enabled = 1u;

    CHECK(ak_rtos_queue_send(&ad, q_sensor, 999, 0) == AK_EPERM, "hook denied payload 999");
    CHECK(ak_rtos_queue_send(&ad, q_sensor, 77, 0) == AK_OK, "hook rewrote 77 -> 770");

    /* 3. Start periodic timer 0 posting 42 to Heartbeat Q1 every 10 ms (10 ticks) */
    CHECK(fn_k2_tmr_start(0, 10, 1, 1, 42).value == 0, "start periodic timer");

    /* 4. Install Kernel-Auto idle gate hook: deny sleep < 5ms, allow >= 5ms */
    ad.idle_enter_hook.fn = sleep_min_5ms;
    ad.idle_enter_hook.default_fuel = 8u;
    ad.idle_enter_hook.enabled = 1u;

    ak_ns_t sleep_budget = 0u;
    CHECK(ak_rtos_try_enter_idle(&ad, &sleep_budget) == AK_OK && sleep_budget == 10000000ULL,
          "10ms sleep allowed by hook");

    /* Advance 7ms -> next deadline is 3ms (< 5ms threshold -> hook denies deep sleep!) */
    CHECK(ak_rtos_advance_ns(&ad, 7000000ULL) == AK_OK, "advance 7ms");
    CHECK(ak_rtos_try_enter_idle(&ad, &sleep_budget) == AK_EPERM && sleep_budget == 3000000ULL,
          "3ms sleep denied by hook");

    /* Advance 5ms (total 12ms -> timer 0 fired at 10ms into Q1!) */
    CHECK(ak_rtos_advance_ns(&ad, 5000000ULL) == AK_OK, "advance +5ms -> 12ms");

    /* 5. Drain BOTH queues (Sensor Q0 + Heartbeat Q1) into unified Completion Ring! */
    ak_cap_t watch[2] = { q_sensor, q_hb };
    uint32_t got = ak_rtos_drain_to_cring(&ad, 1, watch, 2u);
    CHECK(got == 2u, "drained 2 multi-source completions");

    ak_cqe_t c1, c2;
    CHECK(ak_cring_pop(&ad.cring, &c1) == AK_OK && c1.source_id == 0u && c1.value0 == 770u,
          "first CQE from Q0 rewritten to 770");
    CHECK(ak_cring_pop(&ad.cring, &c2) == AK_OK && c2.source_id == 1u && c2.value0 == 42u,
          "second CQE from Q1 timer payload 42");

    /* 6. Revoke Q0 -> stale capability rejected with AK_EREVOKED! */
    CHECK(ak_rtos_queue_revoke(&ad, 0) == AK_OK, "revoke Q0");
    CHECK(ak_rtos_queue_send(&ad, q_sensor, 55, 0) == AK_EREVOKED, "stale cap rejected");
    CHECK(ad.kernel_faults == 0u && ad.trace_count >= 5u, "zero faults & trace populated");

    printf("RTOS_UNIFIED_PASS cap_revoke=ok cring_multi=2 hook_ipc=ok hook_idle=ok trace=%u\n",
           (unsigned)ad.trace_count);
    return 0;
}
