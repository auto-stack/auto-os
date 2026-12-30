/* Freestanding AutoOS v2 5-Task Microkernel + AutoUI LVGL Bridge implementation. */
#include "rtos_ui_bridge_v2.h"

volatile int32_t autoos_v2_foreign_fault = 0;

void ace_foreign_fail(int32_t status)
{
    autoos_v2_foreign_fault = status ? status : -99;
}

static void k2_copy_str(char *dst, size_t cap, const char *src)
{
    if (!dst || cap == 0u) return;
    size_t i = 0u;
    if (src) {
        while (src[i] != '\0' && (i + 1u) < cap) {
            dst[i] = src[i];
            ++i;
        }
    }
    dst[i] = '\0';
}

static int32_t k2_chk(AutoOsV2Ui *rtos, a2x_result r)
{
    if (r.trap != A2X_TRAP_NONE || port_fault != 0u || autoos_v2_foreign_fault != 0) {
        if (rtos) {
            rtos->stats.kernel_traps += 1u;
        }
        return -4;
    }
    return r.value;
}

static void k2_ui_emit_sink(int32_t event_id, int32_t arg, void *ctx)
{
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)ctx;
    if (!rtos || !rtos->initialized) {
        return;
    }
    (void)autoos_v2_ui_post(rtos, event_id, arg);
}

static void k2_ui_emit_str_sink(int32_t event_id, const char *str_arg, void *ctx)
{
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)ctx;
    if (!rtos || !rtos->initialized) {
        return;
    }
    (void)autoos_v2_ui_post_str(rtos, event_id, str_arg);
}

int32_t autoos_v2_ui_post(AutoOsV2Ui *rtos, int32_t event_id, int32_t arg)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    int32_t packed = k2_ipc_pack(event_id, arg);
    int32_t rc = k2_chk(rtos, fn_k2_q_send(K2_Q_UI_EVENTS, packed, 0));
    if (rc == 0) {
        rtos->stats.ipc_sent += 1u;
    } else if (rc == -1) {
        rtos->stats.ipc_dropped += 1u;
    }
    return rc;
}

int32_t autoos_v2_ui_post_str(AutoOsV2Ui *rtos, int32_t event_id, const char *str_arg)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    const char *stable = "";
    if (event_id == APP_EVT_NOTE_CHANGED) {
        k2_copy_str(rtos->str_note, sizeof(rtos->str_note), str_arg);
        stable = rtos->str_note;
    } else if (event_id == APP_EVT_WIFI_SSID_CHANGED) {
        k2_copy_str(rtos->str_wifi_ssid, sizeof(rtos->str_wifi_ssid), str_arg);
        stable = rtos->str_wifi_ssid;
    } else if (event_id == APP_EVT_WIFI_PASS_CHANGED) {
        k2_copy_str(rtos->str_wifi_pass, sizeof(rtos->str_wifi_pass), str_arg);
        stable = rtos->str_wifi_pass;
    } else {
        k2_copy_str(rtos->str_note, sizeof(rtos->str_note), str_arg);
        stable = rtos->str_note;
    }
    uint32_t dirty = app_dispatch_str(&rtos->model, event_id, 0, stable);
    rtos->stats.ipc_sent += 1u;
    rtos->stats.ipc_delivered += 1u;
    if (dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, dirty);
        (void)k2_chk(rtos, fn_k2_q_send(K2_Q_ACTUATOR, 3, 0));
    }
    return 0;
}

int32_t autoos_v2_ui_notify_actuator(AutoOsV2Ui *rtos, int32_t code)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    if (code < 0) {
        code = 0;
    }
    return k2_chk(rtos, fn_k2_q_send(K2_Q_ACTUATOR, code, 0));
}

int32_t autoos_v2_ui_wifi_cmd(AutoOsV2Ui *rtos, int32_t cmd)
{
    if (!rtos || !rtos->initialized || cmd <= 0) {
        return -4;
    }
    return k2_chk(rtos, fn_k2_q_send(K2_Q_WIFI_REQ, cmd, 0));
}

int32_t autoos_v2_ui_request_nvs(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    return k2_chk(rtos, fn_k2_sem_give(K2_SEM_NVS_FLUSH));
}

static uint32_t k2_consume_ui_msg(AutoOsV2Ui *rtos, int32_t packed)
{
    int32_t evt = k2_ipc_unpack_evt(packed);
    int32_t arg = k2_ipc_unpack_arg(packed);
    rtos->stats.ipc_delivered += 1u;
    if (evt == APP_EVT_NOTE_CHANGED && rtos->ui.ta_note) {
        k2_copy_str(rtos->str_note, sizeof(rtos->str_note), lv_textarea_get_text(rtos->ui.ta_note));
        return app_dispatch_str(&rtos->model, evt, arg, rtos->str_note);
    }
    if (evt == APP_EVT_WIFI_SSID_CHANGED && rtos->ui.inp_wifi_ssid) {
        k2_copy_str(rtos->str_wifi_ssid, sizeof(rtos->str_wifi_ssid),
                    lv_textarea_get_text(rtos->ui.inp_wifi_ssid));
        return app_dispatch_str(&rtos->model, evt, arg, rtos->str_wifi_ssid);
    }
    if (evt == APP_EVT_WIFI_PASS_CHANGED && rtos->ui.inp_wifi_pass) {
        k2_copy_str(rtos->str_wifi_pass, sizeof(rtos->str_wifi_pass),
                    lv_textarea_get_text(rtos->ui.inp_wifi_pass));
        return app_dispatch_str(&rtos->model, evt, arg, rtos->str_wifi_pass);
    }
    return app_dispatch(&rtos->model, evt, arg);
}

static uint32_t k2_drain_ui_queue(AutoOsV2Ui *rtos)
{
    uint32_t dirty = 0u;
    for (uint32_t guard = 0u; guard < 32u; ++guard) {
        int32_t msg = k2_chk(rtos, fn_k2_q_recv(K2_TASK_UI, K2_Q_UI_EVENTS, 0));
        if (msg < 0) {
            break;
        }
        dirty |= k2_consume_ui_msg(rtos, msg);
    }
    return dirty;
}

static void k2_run_task_ui(AutoOsV2Ui *rtos)
{
    rtos->stats.ui_runs += 1u;

    /* Capture any direct-delivered Q_UI_EVENTS payload BEFORE calling fn_k2_mtx_lock,
     * because fn_k2_mtx_lock updates task_result[K2_TASK_UI]! */
    if (rtos->task_blocked[K2_TASK_UI] && !rtos->ui_waiting_mtx) {
        rtos->task_blocked[K2_TASK_UI] = false;
        int32_t res = k2_chk(rtos, fn_k2_task_result(K2_TASK_UI));
        if (res > 0) {
            rtos->pending_ui_msg = res;
        }
    }

    /* Acquire Priority-Inheritance Mutex 0 before touching shared AppModel. */
    int32_t lrc = k2_chk(rtos, fn_k2_mtx_lock(K2_TASK_UI, K2_MTX_MODEL, 50));
    if (lrc == -2) {
        /* Contended on MTX_MODEL: owner's priority was automatically boosted via PIP! */
        rtos->task_blocked[K2_TASK_UI] = true;
        rtos->ui_waiting_mtx = true;
        return;
    }
    rtos->ui_waiting_mtx = false;
    rtos->task_blocked[K2_TASK_UI] = false;

    uint32_t dirty = 0u;
    if (rtos->pending_ui_msg > 0) {
        int32_t msg = rtos->pending_ui_msg;
        rtos->pending_ui_msg = 0;
        dirty |= k2_consume_ui_msg(rtos, msg);
    }

    dirty |= k2_drain_ui_queue(rtos);
    if (dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, dirty);
        /* Wake Task 3 (Actuator) whenever UI state changed. */
        (void)k2_chk(rtos, fn_k2_q_send(K2_Q_ACTUATOR, 1, 0));
    }

    (void)lv_timer_handler();

    /* Immediately consume any events emitted by LVGL callbacks/timers on the same frame. */
    uint32_t post_dirty = k2_drain_ui_queue(rtos);
    if (post_dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, post_dirty);
        (void)k2_chk(rtos, fn_k2_q_send(K2_Q_ACTUATOR, 2, 0));
        (void)lv_timer_handler();
    }

    (void)k2_chk(rtos, fn_k2_mtx_unlock(K2_TASK_UI, K2_MTX_MODEL));

    /* Re-arm timed wait on Q_UI_EVENTS. */
    int32_t w = k2_chk(rtos, fn_k2_q_recv(K2_TASK_UI, K2_Q_UI_EVENTS, rtos->ui_timeout_ticks));
    if (w == -2) {
        rtos->task_blocked[K2_TASK_UI] = true;
    } else if (w >= 0) {
        uint32_t late = k2_consume_ui_msg(rtos, w);
        if (late != 0u) {
            (void)app_apply_dirty(&rtos->ui, &rtos->model, late);
        }
        if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_UI, K2_Q_UI_EVENTS, rtos->ui_timeout_ticks)) == -2) {
            rtos->task_blocked[K2_TASK_UI] = true;
        }
    }
}

static void k2_run_task_actuator(AutoOsV2Ui *rtos)
{
    rtos->task_blocked[K2_TASK_ACTUATOR] = false;
    rtos->stats.actuator_runs += 1u;
    /* Drain queued actuator notifications */
    while (k2_chk(rtos, fn_k2_q_recv(K2_TASK_ACTUATOR, K2_Q_ACTUATOR, 0)) >= 0) {}
    if (rtos->hooks.actuator_hook) {
        rtos->hooks.actuator_hook(rtos, rtos->hooks.ctx);
    }
    if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_ACTUATOR, K2_Q_ACTUATOR, -1)) == -2) {
        rtos->task_blocked[K2_TASK_ACTUATOR] = true;
    }
}

static void k2_run_task_wifi(AutoOsV2Ui *rtos)
{
    bool was_blocked = rtos->task_blocked[K2_TASK_WIFI];
    rtos->task_blocked[K2_TASK_WIFI] = false;
    rtos->stats.wifi_runs += 1u;

    int32_t cmds[8];
    uint32_t ncmd = 0u;
    if (was_blocked) {
        int32_t first = k2_chk(rtos, fn_k2_task_result(K2_TASK_WIFI));
        if (first > 0) {
            cmds[ncmd++] = first;
        }
    }
    while (ncmd < 8u) {
        int32_t c = k2_chk(rtos, fn_k2_q_recv(K2_TASK_WIFI, K2_Q_WIFI_REQ, 0));
        if (c <= 0) {
            break;
        }
        cmds[ncmd++] = c;
    }

    if (ncmd > 0u && rtos->hooks.wifi_hook) {
        /* Lock shared AppModel mutex (eligible for PIP boost if UI Task 4 contends) */
        if (k2_chk(rtos, fn_k2_mtx_lock(K2_TASK_WIFI, K2_MTX_MODEL, 50)) == 0) {
            for (uint32_t i = 0u; i < ncmd; ++i) {
                rtos->hooks.wifi_hook(rtos, cmds[i], rtos->hooks.ctx);
            }
            (void)k2_chk(rtos, fn_k2_mtx_unlock(K2_TASK_WIFI, K2_MTX_MODEL));
        }
    }

    if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_WIFI, K2_Q_WIFI_REQ, -1)) == -2) {
        rtos->task_blocked[K2_TASK_WIFI] = true;
    }
}

static void k2_run_task_sensor(AutoOsV2Ui *rtos)
{
    rtos->task_blocked[K2_TASK_SENSOR] = false;
    rtos->stats.sensor_runs += 1u;
    while (k2_chk(rtos, fn_k2_q_recv(K2_TASK_SENSOR, K2_Q_SENSOR, 0)) >= 0) {}

    /* Lock shared AppModel mutex (eligible for PIP boost if UI Task 4 contends) */
    if (k2_chk(rtos, fn_k2_mtx_lock(K2_TASK_SENSOR, K2_MTX_MODEL, 50)) == 0) {
        if (rtos->hooks.sensor_hook) {
            rtos->hooks.sensor_hook(rtos, rtos->hooks.ctx);
        }
        /* Check 10s software timer heartbeat queue */
        if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_SENSOR, K2_Q_HEARTBEAT, 0)) >= 0) {
            rtos->stats.heartbeats += 1u;
            if (rtos->hooks.heartbeat_hook) {
                rtos->hooks.heartbeat_hook(rtos, rtos->hooks.ctx);
            }
        }
        (void)k2_chk(rtos, fn_k2_mtx_unlock(K2_TASK_SENSOR, K2_MTX_MODEL));
    }

    if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_SENSOR, K2_Q_SENSOR, -1)) == -2) {
        rtos->task_blocked[K2_TASK_SENSOR] = true;
    }
}

static void k2_run_task_nvs(AutoOsV2Ui *rtos)
{
    rtos->task_blocked[K2_TASK_NVS] = false;
    rtos->stats.nvs_runs += 1u;
    if (rtos->hooks.nvs_hook) {
        rtos->hooks.nvs_hook(rtos, rtos->hooks.ctx);
    }
    if (k2_chk(rtos, fn_k2_sem_take(K2_TASK_NVS, K2_SEM_NVS_FLUSH, -1)) == -2) {
        rtos->task_blocked[K2_TASK_NVS] = true;
    }
}

static int32_t k2_schedule_until_idle(AutoOsV2Ui *rtos)
{
    int32_t ran = 0;
    for (int32_t guard = 0; guard < 40; ++guard) {
        int32_t tid = k2_chk(rtos, fn_k2_dispatch());
        if (tid == K2_TASK_UI) {
            k2_run_task_ui(rtos);
            ran += 1;
        } else if (tid == K2_TASK_ACTUATOR) {
            k2_run_task_actuator(rtos);
            ran += 1;
        } else if (tid == K2_TASK_WIFI) {
            k2_run_task_wifi(rtos);
            ran += 1;
        } else if (tid == K2_TASK_SENSOR) {
            k2_run_task_sensor(rtos);
            ran += 1;
        } else if (tid == K2_TASK_NVS) {
            k2_run_task_nvs(rtos);
            ran += 1;
        } else {
            (void)k2_chk(rtos, fn_k2_idle());
            rtos->stats.idle_entries += 1u;
            break;
        }
    }
    return ran;
}

int32_t autoos_v2_ui_init(AutoOsV2Ui *rtos,
                          int32_t ui_timeout_ticks,
                          int32_t sensor_period_ticks,
                          const AutoOsV2Hooks *hooks)
{
    if (!rtos || ui_timeout_ticks < 1 || ui_timeout_ticks > 32767 ||
        sensor_period_ticks < 10 || sensor_period_ticks > 32767) {
        return -4;
    }

    uint8_t *raw = (uint8_t *)rtos;
    for (size_t i = 0; i < sizeof(*rtos); ++i) {
        raw[i] = 0u;
    }
    rtos->ui_timeout_ticks = ui_timeout_ticks;
    rtos->sensor_period_ticks = sensor_period_ticks;
    if (hooks) {
        rtos->hooks = *hooks;
    }

    port_fault = 0u;
    autoos_v2_foreign_fault = 0;
    if (k2_chk(rtos, fn_k2_reset(0)) < 0) {
        return -4;
    }

    /* Provision 5 tasks, 5 IPC queues, 1 semaphore, 1 PI mutex, and 2 periodic software timers. */
    (void)k2_chk(rtos, fn_k2_task_create(K2_TASK_NVS, K2_PRIO_NVS));
    (void)k2_chk(rtos, fn_k2_task_create(K2_TASK_SENSOR, K2_PRIO_SENSOR));
    (void)k2_chk(rtos, fn_k2_task_create(K2_TASK_WIFI, K2_PRIO_WIFI));
    (void)k2_chk(rtos, fn_k2_task_create(K2_TASK_ACTUATOR, K2_PRIO_ACTUATOR));
    (void)k2_chk(rtos, fn_k2_task_create(K2_TASK_UI, K2_PRIO_UI));

    (void)k2_chk(rtos, fn_k2_q_init(K2_Q_UI_EVENTS, 16));
    (void)k2_chk(rtos, fn_k2_q_init(K2_Q_SENSOR, 4));
    (void)k2_chk(rtos, fn_k2_q_init(K2_Q_ACTUATOR, 8));
    (void)k2_chk(rtos, fn_k2_q_init(K2_Q_HEARTBEAT, 4));
    (void)k2_chk(rtos, fn_k2_q_init(K2_Q_WIFI_REQ, 8));

    (void)k2_chk(rtos, fn_k2_sem_init(K2_SEM_NVS_FLUSH, 0, 8));
    (void)k2_chk(rtos, fn_k2_mtx_init(K2_MTX_MODEL));

    (void)k2_chk(rtos, fn_k2_tmr_start(K2_TMR_SENSOR, sensor_period_ticks, 1, K2_Q_SENSOR, 1));
    (void)k2_chk(rtos, fn_k2_tmr_start(K2_TMR_HEARTBEAT, 10000, 1, K2_Q_HEARTBEAT, 1));

    app_model_defaults(&rtos->model);
    app_init(&rtos->ui, k2_ui_emit_sink, rtos);
    rtos->ui.emit_event_str = k2_ui_emit_str_sink;
    (void)app_apply_dirty(&rtos->ui, &rtos->model, APP_DIRTY_ALL);
    rtos->initialized = true;

    (void)k2_schedule_until_idle(rtos);
    return (rtos->stats.kernel_traps == 0u) ? 0 : -4;
}

int32_t autoos_v2_ui_step(AutoOsV2Ui *rtos, uint32_t dt_ms)
{
    if (!rtos || !rtos->initialized) {
        return -4;
    }
    if (dt_ms > 0u) {
        lv_tick_inc(dt_ms);
        if (dt_ms <= 4u) {
            for (uint32_t i = 0u; i < dt_ms; ++i) {
                (void)k2_chk(rtos, fn_k2_tick());
            }
        } else {
            uint32_t rem = dt_ms;
            while (rem > 0u) {
                uint32_t chunk = (rem > 32767u) ? 32767u : rem;
                (void)k2_chk(rtos, fn_k2_advance((int32_t)chunk));
                rtos->stats.tickless_jumps += 1u;
                rem -= chunk;
            }
        }
        rtos->stats.total_ticks += dt_ms;
    }
    return k2_schedule_until_idle(rtos);
}

bool autoos_v2_ui_is_idle(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) return false;
    return k2_chk(rtos, fn_k2_asleep()) == 1;
}

int32_t autoos_v2_ui_next_deadline(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) return -4;
    return k2_chk(rtos, fn_k2_next_deadline());
}

int32_t autoos_v2_ui_task_wakes(AutoOsV2Ui *rtos, int32_t tid)
{
    if (!rtos || !rtos->initialized) return -4;
    return k2_chk(rtos, fn_k2_task_wakes(tid));
}

int32_t autoos_v2_ui_switches(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) return -4;
    return k2_chk(rtos, fn_k2_switches());
}

int32_t autoos_v2_ui_pi_boosts(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) return -4;
    return k2_chk(rtos, fn_k2_pi_boosts());
}

int32_t autoos_v2_ui_timer_fires(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) return -4;
    return k2_chk(rtos, fn_k2_timer_fires());
}

void autoos_v2_ui_deinit(AutoOsV2Ui *rtos)
{
    if (!rtos || !rtos->initialized) return;
    app_deinit(&rtos->ui);
    rtos->initialized = false;
}
