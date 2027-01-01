/* Freestanding AutoOS v2 5-Task Microkernel + AutoUI LVGL Bridge (AK-02 Unified).
 *
 * Driven by shared `kernel/core/` primitives:
 *  - `ak_executor_t` Stackless Coroutine Executor polls each runnable k2 task
 *  - `ak_cring_t` Completion Ring unifies Task 2 multi-source (`K2_Q_SENSOR` + `K2_Q_HEARTBEAT`)
 *  - `ak_xcore_channel_t` carries CRC-16 framed `ak_msg_hdr_t` Wi-Fi RPC commands & credentials */
#include "rtos_ui_bridge_v2.h"

volatile int32_t autoos_v2_foreign_fault = 0;

void ace_foreign_fail(int32_t status)
{
    autoos_v2_foreign_fault = status ? status : -99;
}

static size_t k2_strlen(const char *s)
{
    size_t n = 0u;
    if (s) {
        while (s[n] != '\0') {
            ++n;
        }
    }
    return n;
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
        /* Also transmit SSID update as a CRC-16 framed cross-core RPC packet (G-06)! */
        size_t slen = k2_strlen(stable);
        if (slen > AK_XCORE_MAX_PAYLOAD) slen = AK_XCORE_MAX_PAYLOAD;
        if (ak_xcore_send_req(&rtos->wifi_rpc, K2_WIFI_CMD_SET_SSID, stable, (uint16_t)slen, NULL) == AK_OK) {
            rtos->stats.rpc_frames_sent += 1u;
            (void)k2_chk(rtos, fn_k2_q_send(K2_Q_WIFI_REQ, K2_WIFI_CMD_SET_SSID, 0));
        }
    } else if (event_id == APP_EVT_WIFI_PASS_CHANGED) {
        k2_copy_str(rtos->str_wifi_pass, sizeof(rtos->str_wifi_pass), str_arg);
        stable = rtos->str_wifi_pass;
        size_t plen = k2_strlen(stable);
        if (plen > AK_XCORE_MAX_PAYLOAD) plen = AK_XCORE_MAX_PAYLOAD;
        if (ak_xcore_send_req(&rtos->wifi_rpc, K2_WIFI_CMD_SET_PASS, stable, (uint16_t)plen, NULL) == AK_OK) {
            rtos->stats.rpc_frames_sent += 1u;
            (void)k2_chk(rtos, fn_k2_q_send(K2_Q_WIFI_REQ, K2_WIFI_CMD_SET_PASS, 0));
        }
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
    /* Frame P4 -> C6 command via CRC-16 ak_msg_hdr_t RPC channel before waking Task 5! */
    const char *extra = NULL;
    uint16_t extra_len = 0u;
    if (cmd == K2_WIFI_CMD_CONNECT && rtos->str_wifi_ssid[0] != '\0') {
        extra = rtos->str_wifi_ssid;
        extra_len = (uint16_t)k2_strlen(extra);
        if (extra_len > AK_XCORE_MAX_PAYLOAD) {
            extra_len = AK_XCORE_MAX_PAYLOAD;
        }
    }
    ak_status_t xrc = ak_xcore_send_req(&rtos->wifi_rpc, (uint16_t)cmd, extra, extra_len, NULL);
    if (xrc == AK_OK) {
        rtos->stats.rpc_frames_sent += 1u;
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

/* ==================== 5 Stackless Coroutine Poll Tasks (ak_executor_t) ==================== */

static ak_poll_t k2_poll_task_ui(void *state, ak_waker_t *waker, ak_ns_t now_ns)
{
    (void)waker;
    (void)now_ns;
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)state;
    rtos->stats.ui_runs += 1u;

    if (rtos->task_blocked[K2_TASK_UI] && !rtos->ui_waiting_mtx) {
        rtos->task_blocked[K2_TASK_UI] = false;
        int32_t res = k2_chk(rtos, fn_k2_task_result(K2_TASK_UI));
        if (res > 0) {
            rtos->pending_ui_msg = res;
        }
    }

    int32_t lrc = k2_chk(rtos, fn_k2_mtx_lock(K2_TASK_UI, K2_MTX_MODEL, 50));
    if (lrc == -2) {
        rtos->task_blocked[K2_TASK_UI] = true;
        rtos->ui_waiting_mtx = true;
        return AK_POLL_PENDING;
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
        (void)k2_chk(rtos, fn_k2_q_send(K2_Q_ACTUATOR, 1, 0));
    }

    (void)lv_timer_handler();

    uint32_t post_dirty = k2_drain_ui_queue(rtos);
    if (post_dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, post_dirty);
        (void)k2_chk(rtos, fn_k2_q_send(K2_Q_ACTUATOR, 2, 0));
        (void)lv_timer_handler();
    }

    (void)k2_chk(rtos, fn_k2_mtx_unlock(K2_TASK_UI, K2_MTX_MODEL));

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
    return AK_POLL_PENDING;
}

static ak_poll_t k2_poll_task_actuator(void *state, ak_waker_t *waker, ak_ns_t now_ns)
{
    (void)waker;
    (void)now_ns;
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)state;
    rtos->task_blocked[K2_TASK_ACTUATOR] = false;
    rtos->stats.actuator_runs += 1u;
    while (k2_chk(rtos, fn_k2_q_recv(K2_TASK_ACTUATOR, K2_Q_ACTUATOR, 0)) >= 0) {}
    if (rtos->hooks.actuator_hook) {
        rtos->hooks.actuator_hook(rtos, rtos->hooks.ctx);
    }
    if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_ACTUATOR, K2_Q_ACTUATOR, -1)) == -2) {
        rtos->task_blocked[K2_TASK_ACTUATOR] = true;
    }
    return AK_POLL_PENDING;
}

static ak_poll_t k2_poll_task_wifi(void *state, ak_waker_t *waker, ak_ns_t now_ns)
{
    (void)waker;
    (void)now_ns;
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)state;
    bool was_blocked = rtos->task_blocked[K2_TASK_WIFI];
    rtos->task_blocked[K2_TASK_WIFI] = false;
    rtos->stats.wifi_runs += 1u;

    /* Drain wake notifications from k2 queue */
    if (was_blocked) {
        (void)k2_chk(rtos, fn_k2_task_result(K2_TASK_WIFI));
    }
    while (k2_chk(rtos, fn_k2_q_recv(K2_TASK_WIFI, K2_Q_WIFI_REQ, 0)) >= 0) {}

    /* Process CRC-16 verified ak_msg_hdr_t framed RPC requests from ak_xcore_channel_t! */
    ak_xcore_frame_t req;
    int32_t cmds[AK_XCORE_RING_CAP];
    uint32_t seqs[AK_XCORE_RING_CAP];
    uint32_t ncmd = 0u;
    while (ncmd < AK_XCORE_RING_CAP && ak_xcore_recv_req(&rtos->wifi_rpc, &req) == AK_OK) {
        uint16_t op = req.hdr.opcode;
        if (op == K2_WIFI_CMD_SET_SSID || op == K2_WIFI_CMD_SET_PASS) {
            /* Framed credential update verified & acknowledged via RX Completion Ring */
            (void)ak_xcore_send_resp(&rtos->wifi_rpc, op, req.hdr.seq, AK_OK, NULL, 0u);
            ak_xcore_frame_t resp;
            ak_status_t st = AK_OK;
            if (ak_xcore_recv_resp(&rtos->wifi_rpc, &resp, &st) == AK_OK && st == AK_OK) {
                rtos->stats.rpc_frames_ok += 1u;
            }
        } else {
            cmds[ncmd] = (int32_t)op;
            seqs[ncmd] = req.hdr.seq;
            ncmd += 1u;
        }
    }

    if (ncmd > 0u && rtos->hooks.wifi_hook) {
        if (k2_chk(rtos, fn_k2_mtx_lock(K2_TASK_WIFI, K2_MTX_MODEL, 50)) == 0) {
            for (uint32_t i = 0u; i < ncmd; ++i) {
                rtos->hooks.wifi_hook(rtos, cmds[i], rtos->hooks.ctx);
                (void)ak_xcore_send_resp(&rtos->wifi_rpc, (uint16_t)cmds[i], seqs[i], AK_OK, NULL, 0u);
                ak_xcore_frame_t resp;
                ak_status_t st = AK_OK;
                if (ak_xcore_recv_resp(&rtos->wifi_rpc, &resp, &st) == AK_OK && st == AK_OK) {
                    rtos->stats.rpc_frames_ok += 1u;
                }
            }
            (void)k2_chk(rtos, fn_k2_mtx_unlock(K2_TASK_WIFI, K2_MTX_MODEL));
        }
    }

    if (k2_chk(rtos, fn_k2_q_recv(K2_TASK_WIFI, K2_Q_WIFI_REQ, -1)) == -2) {
        rtos->task_blocked[K2_TASK_WIFI] = true;
    }
    return AK_POLL_PENDING;
}

static ak_poll_t k2_poll_task_sensor(void *state, ak_waker_t *waker, ak_ns_t now_ns)
{
    (void)waker;
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)state;
    bool was_blocked = rtos->task_blocked[K2_TASK_SENSOR];
    rtos->task_blocked[K2_TASK_SENSOR] = false;
    rtos->stats.sensor_runs += 1u;

    /* Capture direct-delivered TMR0 -> Q_SENSOR payload when woken from blocked state! */
    if (was_blocked) {
        int32_t direct = k2_chk(rtos, fn_k2_task_result(K2_TASK_SENSOR));
        if (direct >= 0) {
            ak_cqe_t cqe = {
                .user_tag = K2_Q_SENSOR,
                .status = AK_OK,
                .source_kind = AK_OBJ_TIMER,
                .source_id = K2_Q_SENSOR,
                .value0 = (uint64_t)(uint32_t)direct,
                .value1 = now_ns,
            };
            (void)ak_cring_push(&rtos->sensor_cring, &cqe);
        }
    }

    /* Aggregate BOTH K2_Q_SENSOR and K2_Q_HEARTBEAT into shared kernel/core Completion Ring! */
    int32_t v;
    while ((v = k2_chk(rtos, fn_k2_q_recv(K2_TASK_SENSOR, K2_Q_SENSOR, 0))) >= 0) {
        ak_cqe_t cqe = {
            .user_tag = K2_Q_SENSOR,
            .status = AK_OK,
            .source_kind = AK_OBJ_QUEUE,
            .source_id = K2_Q_SENSOR,
            .value0 = (uint64_t)(uint32_t)v,
            .value1 = now_ns,
        };
        (void)ak_cring_push(&rtos->sensor_cring, &cqe);
    }
    while ((v = k2_chk(rtos, fn_k2_q_recv(K2_TASK_SENSOR, K2_Q_HEARTBEAT, 0))) >= 0) {
        ak_cqe_t cqe = {
            .user_tag = K2_Q_HEARTBEAT,
            .status = AK_OK,
            .source_kind = AK_OBJ_TIMER,
            .source_id = K2_Q_HEARTBEAT,
            .value0 = (uint64_t)(uint32_t)v,
            .value1 = now_ns,
        };
        (void)ak_cring_push(&rtos->sensor_cring, &cqe);
    }

    if (k2_chk(rtos, fn_k2_mtx_lock(K2_TASK_SENSOR, K2_MTX_MODEL, 50)) == 0) {
        bool saw_sensor = false;
        bool saw_hb = false;
        ak_cqe_t cqe;
        while (ak_cring_pop(&rtos->sensor_cring, &cqe) == AK_OK) {
            rtos->stats.sensor_cring_events += 1u;
            if (cqe.source_id == K2_Q_SENSOR) {
                saw_sensor = true;
            } else if (cqe.source_id == K2_Q_HEARTBEAT) {
                saw_hb = true;
            }
        }
        /* Always execute sensor hook on first init pass or sensor CQE arrival */
        if ((saw_sensor || rtos->stats.sensor_runs == 1u) && rtos->hooks.sensor_hook) {
            rtos->hooks.sensor_hook(rtos, rtos->hooks.ctx);
        }
        if (saw_hb) {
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
    return AK_POLL_PENDING;
}

static ak_poll_t k2_poll_task_nvs(void *state, ak_waker_t *waker, ak_ns_t now_ns)
{
    (void)waker;
    (void)now_ns;
    AutoOsV2Ui *rtos = (AutoOsV2Ui *)state;
    rtos->task_blocked[K2_TASK_NVS] = false;
    rtos->stats.nvs_runs += 1u;
    if (rtos->hooks.nvs_hook) {
        rtos->hooks.nvs_hook(rtos, rtos->hooks.ctx);
    }
    if (k2_chk(rtos, fn_k2_sem_take(K2_TASK_NVS, K2_SEM_NVS_FLUSH, -1)) == -2) {
        rtos->task_blocked[K2_TASK_NVS] = true;
    }
    return AK_POLL_PENDING;
}

/* Schedule runnable k2 tasks through shared kernel/core `ak_executor_t` (respecting k2 PIP)! */
static int32_t k2_schedule_until_idle(AutoOsV2Ui *rtos)
{
    int32_t ran = 0;
    ak_ns_t now_ns = (ak_ns_t)rtos->stats.total_ticks * 1000000ULL;
    for (int32_t guard = 0; guard < 40; ++guard) {
        int32_t tid = k2_chk(rtos, fn_k2_dispatch());
        if (tid >= K2_TASK_NVS && tid <= K2_TASK_WIFI) {
            int32_t exec_id = rtos->exec_task_ids[tid];
            rtos->async_exec.ready_mask = 0u;
            (void)ak_exec_wake(&rtos->async_exec, (uint8_t)exec_id);
            uint32_t polls = ak_exec_run(&rtos->async_exec, now_ns, 1u);
            rtos->stats.exec_polls += polls;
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

    /* Initialize shared kernel/core Stackless Executor, Completion Ring & Cross-Core RPC */
    ak_exec_init(&rtos->async_exec);
    rtos->exec_task_ids[K2_TASK_NVS]      = ak_exec_spawn(&rtos->async_exec, K2_PRIO_NVS,      k2_poll_task_nvs,      rtos);
    rtos->exec_task_ids[K2_TASK_SENSOR]   = ak_exec_spawn(&rtos->async_exec, K2_PRIO_SENSOR,   k2_poll_task_sensor,   rtos);
    rtos->exec_task_ids[K2_TASK_WIFI]     = ak_exec_spawn(&rtos->async_exec, K2_PRIO_WIFI,     k2_poll_task_wifi,     rtos);
    rtos->exec_task_ids[K2_TASK_ACTUATOR] = ak_exec_spawn(&rtos->async_exec, K2_PRIO_ACTUATOR, k2_poll_task_actuator, rtos);
    rtos->exec_task_ids[K2_TASK_UI]       = ak_exec_spawn(&rtos->async_exec, K2_PRIO_UI,       k2_poll_task_ui,       rtos);
    rtos->async_exec.ready_mask = 0u;

    (void)ak_cring_init(&rtos->sensor_cring, rtos->sensor_cqe_buf, 8u);
    (void)ak_xcore_init(&rtos->wifi_rpc, 1u /* P4 host */, 2u /* C6 coprocessor */);

    port_fault = 0u;
    autoos_v2_foreign_fault = 0;
    if (k2_chk(rtos, fn_k2_reset(0)) < 0) {
        return -4;
    }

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
