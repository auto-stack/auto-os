/* Freestanding AutoOS RTOS Kernel (core/kernel.at) + AutoUI LVGL (core/tab5_suite.at)
 * Unified Multi-Task Bridge implementation. */
#include "rtos_ui_bridge.h"

volatile int32_t autoos_foreign_fault = 0;

/* Satisfy external symbol referenced by a2c-generated kernel code without host runtime. */
void ace_foreign_fail(int32_t status)
{
    autoos_foreign_fault = status ? status : -99;
}

static int32_t rtos_check(AutoOsRtosUi *rtos, a2x_result r)
{
    if (r.trap != A2X_TRAP_NONE || port_fault != 0u || autoos_foreign_fault != 0) {
        if (rtos) {
            rtos->stats.kernel_traps += 1u;
        }
        return -4;
    }
    return r.value;
}

static void rtos_stage_push(AutoOsRtosUi *rtos, int32_t packed)
{
    if (rtos->stage_count >= AUTOOS_IPC_STAGE_CAP) {
        rtos->stats.ipc_dropped += 1u;
        return;
    }
    rtos->stage_buf[rtos->stage_tail] = packed;
    rtos->stage_tail = (rtos->stage_tail + 1u) % AUTOOS_IPC_STAGE_CAP;
    rtos->stage_count += 1u;
    rtos->stats.ipc_staged_sends += 1u;
}

static void rtos_stage_flush_to_kernel(AutoOsRtosUi *rtos)
{
    while (rtos->stage_count > 0u) {
        int32_t depth = rtos_check(rtos, fn_depth());
        if (depth < 0 || depth >= 2) {
            break;
        }
        int32_t packed = rtos->stage_buf[rtos->stage_head];
        int32_t rc = rtos_check(rtos, fn_send(packed, 0));
        if (rc < 0) {
            break;
        }
        rtos->stage_head = (rtos->stage_head + 1u) % AUTOOS_IPC_STAGE_CAP;
        rtos->stage_count -= 1u;
        rtos->stats.ipc_queued_sends += 1u;
    }
}

/* LVGL event sink wired to app_init(): every touch click & 100ms timer flows into fn_send(). */
static void rtos_ui_emit_sink(int32_t event_id, int32_t arg, void *ctx)
{
    AutoOsRtosUi *rtos = (AutoOsRtosUi *)ctx;
    if (!rtos || !rtos->initialized) {
        return;
    }
    (void)autoos_rtos_ui_post(rtos, event_id, arg);
}

int32_t autoos_rtos_ui_post(AutoOsRtosUi *rtos, int32_t event_id, int32_t arg)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    int32_t packed = autoos_ipc_pack(event_id, arg);

    /* Preserve strict FIFO ordering if staging ring is non-empty. */
    if (rtos->stage_count > 0u) {
        rtos_stage_flush_to_kernel(rtos);
        if (rtos->stage_count > 0u) {
            rtos_stage_push(rtos, packed);
            return 0;
        }
    }

    bool was_blocked = rtos->task2_blocked;
    int32_t rc = rtos_check(rtos, fn_send(packed, 0));
    if (rc == 0) {
        if (was_blocked) {
            /* fn_send directly woke Task 2 inside core/kernel.at */
            rtos->stats.ipc_direct_sends += 1u;
        } else {
            rtos->stats.ipc_queued_sends += 1u;
        }
        return 0;
    }
    if (rc == -1) {
        /* 2-slot kernel FIFO temporarily full; stage until Task 2 drains. */
        rtos_stage_push(rtos, packed);
        return 0;
    }
    return rc;
}

static uint32_t rtos_consume_packed(AutoOsRtosUi *rtos, int32_t packed)
{
    int32_t evt = autoos_ipc_unpack_evt(packed);
    int32_t arg = autoos_ipc_unpack_arg(packed);
    rtos->stats.ipc_delivered += 1u;
    return app_dispatch(&rtos->model, evt, arg);
}

static uint32_t rtos_drain_kernel_fifo(AutoOsRtosUi *rtos)
{
    uint32_t dirty = 0u;
    for (uint32_t guard = 0u; guard < 64u; ++guard) {
        rtos_stage_flush_to_kernel(rtos);
        int32_t msg = rtos_check(rtos, fn_wait(AUTOOS_TASK_UI, 0));
        if (msg < 0) {
            break;
        }
        dirty |= rtos_consume_packed(rtos, msg);
    }
    return dirty;
}

static void rtos_run_task2(AutoOsRtosUi *rtos)
{
    uint32_t dirty = 0u;
    rtos->stats.task2_runs += 1u;

    if (rtos->task2_blocked) {
        rtos->task2_blocked = false;
        int32_t res = rtos_check(rtos, fn_result(AUTOOS_TASK_UI));
        if (res >= 0) {
            dirty |= rtos_consume_packed(rtos, res);
        } else if (res == -3) {
            rtos->stats.task2_timeouts += 1u;
        }
    }

    /* Drain any queued IPC messages from kernel.at FIFO before LVGL render. */
    dirty |= rtos_drain_kernel_fifo(rtos);
    if (dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, dirty);
    }

    /* Pump LVGL layout, animations, input devices, and 100ms generated timer. */
    (void)lv_timer_handler();

    /* LVGL callbacks (touch clicks / 100ms timer) may have called fn_send();
     * drain and apply immediately so the UI reflects events without extra frame lag. */
    uint32_t post_dirty = rtos_drain_kernel_fifo(rtos);
    if (post_dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, post_dirty);
        (void)lv_timer_handler();
    }

    /* Re-arm Task 2 receive wait in core/kernel.at. */
    rtos_stage_flush_to_kernel(rtos);
    int32_t w = rtos_check(rtos, fn_wait(AUTOOS_TASK_UI, rtos->ui_timeout_ticks));
    if (w == -2) {
        rtos->task2_blocked = true;
    } else if (w >= 0) {
        uint32_t late_dirty = rtos_consume_packed(rtos, w);
        if (late_dirty != 0u) {
            (void)app_apply_dirty(&rtos->ui, &rtos->model, late_dirty);
        }
        if (rtos_check(rtos, fn_wait(AUTOOS_TASK_UI, rtos->ui_timeout_ticks)) == -2) {
            rtos->task2_blocked = true;
        }
    }
}

static void rtos_run_task1(AutoOsRtosUi *rtos)
{
    rtos->task1_blocked = false;
    rtos->stats.task1_runs += 1u;
    if (rtos->bg_hook) {
        rtos->bg_hook(rtos, rtos->bg_ctx);
    }
    int32_t s = rtos_check(rtos, fn_sleep(AUTOOS_TASK_BG, rtos->bg_period_ticks));
    if (s == -2) {
        rtos->task1_blocked = true;
    }
}

static int32_t rtos_schedule_until_idle(AutoOsRtosUi *rtos)
{
    int32_t ran = 0;
    for (int32_t guard = 0; guard < 16; ++guard) {
        int32_t next = rtos_check(rtos, fn_dispatch());
        if (next == AUTOOS_TASK_UI) {
            rtos_run_task2(rtos);
            ran += 1;
        } else if (next == AUTOOS_TASK_BG) {
            rtos_run_task1(rtos);
            ran += 1;
        } else {
            (void)rtos_check(rtos, fn_idle());
            rtos->stats.idle_entries += 1u;
            break;
        }
    }
    return ran;
}

int32_t autoos_rtos_ui_init(AutoOsRtosUi *rtos,
                            int32_t ui_timeout_ticks,
                            int32_t bg_period_ticks,
                            AutoOsBgHook bg_hook,
                            void *bg_ctx)
{
    if (!rtos || ui_timeout_ticks < 1 || ui_timeout_ticks > 32767 ||
        bg_period_ticks < 1 || bg_period_ticks > 32767) {
        return -4;
    }

    /* Zero struct without libc memset (freestanding C11). */
    uint8_t *raw = (uint8_t *)rtos;
    for (size_t i = 0; i < sizeof(*rtos); ++i) {
        raw[i] = 0u;
    }

    rtos->ui_timeout_ticks = ui_timeout_ticks;
    rtos->bg_period_ticks = bg_period_ticks;
    rtos->bg_hook = bg_hook;
    rtos->bg_ctx = bg_ctx;

    port_fault = 0u;
    autoos_foreign_fault = 0;
    if (rtos_check(rtos, fn_reset(0)) < 0) {
        return -4;
    }

    /* Initialize AutoUI model defaults and wire LVGL callbacks to kernel fn_send(). */
    app_model_defaults(&rtos->model);
    app_init(&rtos->ui, rtos_ui_emit_sink, rtos);
    (void)app_apply_dirty(&rtos->ui, &rtos->model, APP_DIRTY_ALL);
    rtos->initialized = true;

    /* Run initial dispatch: High-priority Task 2 renders initial screen and blocks,
     * then Low-priority Task 1 runs initial background pass and sleeps, then idle. */
    (void)rtos_schedule_until_idle(rtos);
    return (rtos->stats.kernel_traps == 0u) ? 0 : -4;
}

int32_t autoos_rtos_ui_step(AutoOsRtosUi *rtos, uint32_t dt_ms)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }

    if (dt_ms > 0u) {
        lv_tick_inc(dt_ms);
        if (dt_ms <= 4u) {
            for (uint32_t i = 0u; i < dt_ms; ++i) {
                (void)rtos_check(rtos, fn_tick());
            }
        } else {
            int32_t delta = (int32_t)(dt_ms & 65535u);
            int32_t whole = (dt_ms >= 65536u) ? 1 : 0;
            (void)rtos_check(rtos, fn_advance(delta, whole));
            rtos->stats.tickless_jumps += 1u;
        }
        rtos->stats.total_ticks += dt_ms;
    }

    return rtos_schedule_until_idle(rtos);
}

bool autoos_rtos_ui_is_idle(AutoOsRtosUi *rtos)
{
    if (!rtos || !rtos->initialized) {
        return false;
    }
    return rtos_check(rtos, fn_asleep()) == 1;
}

int32_t autoos_rtos_ui_task_wakes(AutoOsRtosUi *rtos, int32_t task_id)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    return rtos_check(rtos, fn_wakes(task_id));
}

int32_t autoos_rtos_ui_queue_depth(AutoOsRtosUi *rtos)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    return rtos_check(rtos, fn_depth());
}

void autoos_rtos_ui_deinit(AutoOsRtosUi *rtos)
{
    if (!rtos || !rtos->initialized) {
        return;
    }
    app_deinit(&rtos->ui);
    rtos->initialized = false;
}
