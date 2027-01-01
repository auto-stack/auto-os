/* Host Offline Unit Tests for AutoKernel Core Shared Primitives (`kernel/core/`). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "autokernel/ak_types.h"
#include "autokernel/ak_time.h"
#include "autokernel/ak_ring.h"
#include "autokernel/ak_async.h"
#include "autokernel/ak_abi.h"
#include "autokernel/ak_hook.h"

#define CHECK(cond, msg) do { \
    if (!(cond)) { \
        fprintf(stderr, "CORE_TEST FAIL line=%d: %s\n", __LINE__, msg); \
        exit(1); \
    } \
} while (0)

static void test_caps(void)
{
    ak_cap_t null_cap = AK_CAP_NULL;
    CHECK(!ak_cap_is_valid(null_cap), "null cap invalid");

    ak_cap_t parent = ak_cap_make(3, 7, AK_OBJ_RING, 1, AK_RIGHT_READ | AK_RIGHT_WRITE | AK_RIGHT_GRANT);
    CHECK(ak_cap_is_valid(parent), "parent valid");
    CHECK(ak_cap_has_rights(parent, AK_RIGHT_READ | AK_RIGHT_WRITE), "parent has rw");
    CHECK(!ak_cap_has_rights(parent, AK_RIGHT_CONTROL), "parent lacks control");

    ak_cap_t ro = ak_cap_derive(parent, AK_RIGHT_READ);
    CHECK(ak_cap_is_valid(ro) && ro.slot == 3 && ro.gen == 7, "derived preserves slot/gen");
    CHECK(ak_cap_has_rights(ro, AK_RIGHT_READ) && !ak_cap_has_rights(ro, AK_RIGHT_WRITE), "attenuated rights");
    CHECK(!ak_cap_is_valid(ak_cap_derive(ro, AK_RIGHT_READ)), "cannot re-derive without GRANT");
}

static void test_time_wrap(void)
{
    /* 54-bit hardware counter wrap near 2^54 - 1 */
    uint64_t origin = (UINT64_C(1) << 54) - 5000u;
    uint64_t after = (origin + 12345u) & AK_CLOCK54_MASK;
    CHECK(ak_clock54_reached(after, origin), "54-bit wrap reached");
    CHECK(!ak_clock54_reached(origin, after), "54-bit wrap reverse not reached");
    uint32_t rem = 0u;
    uint64_t q = ak_clock54_periods(ak_clock54_elapsed(after, origin), 1000u, &rem);
    CHECK(q == 12u && rem == 345u, "54-bit base-4096 periods exact");

    /* 16-bit logical tick wrap (65534 -> 2) */
    CHECK(ak_tick16_reached(2u, 65534u), "16-bit wrap reached");
    CHECK(ak_tick16_remaining(65534u, 2u) == 4u, "16-bit remaining across wrap");
    CHECK(!ak_tick16_reached(65534u, 2u), "16-bit before deadline not reached");

    /* 64-bit ns deadline */
    CHECK(!ak_ns_reached(1000u, 2500u), "ns before deadline");
    CHECK(ak_ns_remaining(1000u, 2500u) == 1500u, "ns remaining");
    CHECK(ak_ns_reached(2500u, 2500u) && ak_ns_remaining(2500u, 2500u) == 0u, "ns exact reached");
    CHECK(!ak_ns_reached(999999u, AK_DEADLINE_NONE), "NONE never reached");
}

static void test_rings(void)
{
    ak_cqe_t cbuf[4];
    ak_cring_t cr;
    CHECK(ak_cring_init(&cr, cbuf, 3) == AK_EINVAL, "non-pow2 rejected");
    CHECK(ak_cring_init(&cr, cbuf, 4) == AK_OK, "pow2 accepted");
    CHECK(ak_cring_is_empty(&cr) && ak_cring_cap(&cr) == 4u, "empty cap 4");

    for (uint32_t i = 0u; i < 4u; ++i) {
        ak_cqe_t e = { .user_tag = 100u + i, .status = 0, .source_kind = AK_OBJ_QUEUE, .value0 = i * 10u };
        CHECK(ak_cring_push(&cr, &e) == AK_OK, "push cqe");
    }
    ak_cqe_t overflow = { .user_tag = 999u };
    CHECK(ak_cring_push(&cr, &overflow) == AK_EFULL && cr.dropped == 1u, "full drops and counts");

    ak_cqe_t out;
    CHECK(ak_cring_pop(&cr, &out) == AK_OK && out.user_tag == 100u && out.value0 == 0u, "pop 0");
    CHECK(ak_cring_pop(&cr, &out) == AK_OK && out.user_tag == 101u && out.value0 == 10u, "pop 1");
    ak_cqe_t wrap1 = { .user_tag = 200u, .value0 = 42u };
    CHECK(ak_cring_push(&cr, &wrap1) == AK_OK, "wrap push");
    CHECK(ak_cring_pop(&cr, &out) == AK_OK && out.user_tag == 102u, "pop 2");
    CHECK(ak_cring_pop(&cr, &out) == AK_OK && out.user_tag == 103u, "pop 3");
    CHECK(ak_cring_pop(&cr, &out) == AK_OK && out.user_tag == 200u && out.value0 == 42u, "pop wrap");
    CHECK(ak_cring_pop(&cr, &out) == AK_EAGAIN, "empty returns EAGAIN");
}

typedef struct {
    int stage;
    int order[8];
    int *order_len;
    int id;
    ak_waker_t saved_waker;
    bool has_waker;
} demo_coro_t;

static ak_poll_t coro_high(void *st, ak_waker_t *w, ak_ns_t now_ns)
{
    demo_coro_t *c = (demo_coro_t *)st;
    c->order[(*c->order_len)++] = c->id;
    if (c->stage == 0) {
        c->stage = 1;
        c->saved_waker = *w;
        c->has_waker = true;
        return AK_POLL_PENDING;
    }
    if (c->stage == 1) {
        c->stage = 2;
        (void)ak_exec_set_deadline(w->exec, w->task_id, now_ns + 5000u);
        return AK_POLL_PENDING;
    }
    return AK_POLL_READY;
}

static ak_poll_t coro_low(void *st, ak_waker_t *w, ak_ns_t now_ns)
{
    (void)w;
    (void)now_ns;
    demo_coro_t *c = (demo_coro_t *)st;
    c->order[(*c->order_len)++] = c->id;
    return AK_POLL_READY;
}

static void test_async_executor(void)
{
    ak_executor_t exec;
    ak_exec_init(&exec);

    int order[8] = { 0 };
    int order_len = 0;
    demo_coro_t hi = { .stage = 0, .order_len = &order_len, .id = 2 };
    demo_coro_t lo = { .stage = 0, .order_len = &order_len, .id = 1 };
    memcpy(hi.order, order, sizeof(order));

    /* Use shared trace buffer via pointer trick */
    demo_coro_t hi2 = { 0 }, lo2 = { 0 };
    hi2.id = 2; hi2.order_len = &order_len;
    lo2.id = 1; lo2.order_len = &order_len;

    int32_t t_lo = ak_exec_spawn(&exec, 5, coro_low, &lo2);
    int32_t t_hi = ak_exec_spawn(&exec, 24, coro_high, &hi2);
    CHECK(t_lo >= 0 && t_hi >= 0, "spawn both");

    /* Run at t=1000: high runs first (yields pending), then low runs and completes. */
    uint32_t ran = ak_exec_run(&exec, 1000u, 10u);
    CHECK(ran == 2u && order_len == 2, "both polled");
    CHECK(hi2.order[0] == 2 && lo2.order[1] == 1, "high priority polled before low");
    CHECK(ak_exec_next_deadline(&exec, 1000u) == AK_DEADLINE_NONE, "no deadline yet");

    /* Wake high externally via saved Waker -> arms 5000ns timer deadline */
    ak_waker_wake(&hi2.saved_waker);
    CHECK(ak_exec_run(&exec, 1000u, 10u) == 1u, "woken high polled");
    CHECK(ak_exec_next_deadline(&exec, 1000u) == 5000u, "tickless next deadline == 5000ns");

    /* Jump directly to t=6000 -> timer wakes high and it completes */
    CHECK(ak_exec_run(&exec, 6000u, 10u) == 1u, "timer woke high");
    CHECK(exec.tasks[t_hi].completed == 1u && exec.active_mask == 0u, "all completed");
    (void)hi;
    (void)lo;
}

static ak_status_t deny_deep_sleep_hook(ak_hook_ctx_t *ctx, void *user_data)
{
    uint32_t *min_sleep_ms = (uint32_t *)user_data;
    ctx->fuel_used += 2u;
    if (ctx->arg0 < (uint64_t)(*min_sleep_ms)) {
        ctx->decision = (int32_t)AK_HOOK_DENY;
    } else {
        ctx->decision = (int32_t)AK_HOOK_ALLOW;
    }
    return AK_OK;
}

static ak_status_t runaway_hook(ak_hook_ctx_t *ctx, void *user_data)
{
    (void)user_data;
    ctx->fuel_used = 999u; /* exceeds fuel_budget */
    return AK_OK;
}

static void test_abi_and_hooks(void)
{
    ak_msg_hdr_t hdr = {
        .magic = AK_MSG_MAGIC,
        .version = AK_ABI_VERSION,
        .kind = AK_MSG_RPC_REQ,
        .src_domain = 1,
        .dst_domain = 2,
        .opcode = 0x0101u,
        .seq = 7u,
        .payload_len = 0u,
        .crc16 = 0u,
    };
    CHECK(ak_msg_hdr_valid(&hdr), "valid msg header");
    hdr.crc16 = ak_crc16_ccitt((const uint8_t *)&hdr, sizeof(hdr));
    CHECK(hdr.crc16 != 0u, "non-zero crc16");

    uint32_t min_ms = 50u;
    ak_hook_slot_t slot = { .fn = deny_deep_sleep_hook, .user_data = &min_ms, .default_fuel = 16u, .enabled = 1u };
    ak_hook_ctx_t ctx = { .point = AK_HOOK_IDLE_ENTER, .arg0 = 10u };
    CHECK(ak_hook_invoke(&slot, &ctx) == AK_OK && ctx.decision == AK_HOOK_DENY, "short sleep denied by hook");
    ctx.arg0 = 100u;
    CHECK(ak_hook_invoke(&slot, &ctx) == AK_OK && ctx.decision == AK_HOOK_ALLOW, "long sleep allowed by hook");

    ak_hook_slot_t bad = { .fn = runaway_hook, .user_data = NULL, .default_fuel = 8u, .enabled = 1u };
    ak_hook_ctx_t bad_ctx = { .point = AK_HOOK_SCHED_PICK, .fuel_budget = 8u };
    CHECK(ak_hook_invoke(&bad, &bad_ctx) == AK_EFAULT && bad_ctx.decision == AK_HOOK_DENY, "fuel overrun caught");
}

int main(void)
{
    test_caps();
    test_time_wrap();
    test_rings();
    test_async_executor();
    test_abi_and_hooks();
    printf("AUTOKERNEL_CORE_PASS caps=ok time54_64=ok rings=ok async_exec=ok hooks_fuel=ok\n");
    return 0;
}
