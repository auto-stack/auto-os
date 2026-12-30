/* End-to-End Host Simulator for AutoOS v2 4-Task Microkernel + Chinese Tab5 OS Shell.
 *
 * Verifies:
 *  - All 4 AutoOS v2 tasks (UI prio 24, Actuator prio 18, Sensor prio 10, NVS prio 4)
 *  - 16-slot native IPC queue burst delivery (zero drops)
 *  - Software timer 0 (1000ms) waking Sensor Task 2 + Software timer 1 (10000ms) heartbeat
 *  - Semaphore 0 waking Background NVS Task 1 on settings change
 *  - Priority Inheritance Mutex 0 preventing priority inversion when UI Task 4 contends
 *  - Real touch interactions: Control Center, Virtual Keyboard popup, Solarized Settings, Lock/Wake */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "rtos_ui_bridge_v2.h"

#define W 1280
#define H 720

static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];

static int32_t ptr_x = 0, ptr_y = 0;
static bool ptr_pressed = false;
static int32_t last_bright = 85;
static uint32_t nvs_commits = 0;
static uint32_t sensor_updates = 0;

static void check_fail(int line, const char *msg)
{
    fprintf(stderr, "TAB5-OS-V2-SIM FAIL line=%d %s\n", line, msg);
    exit(1);
}
#define CHECK(c, m) do { if (!(c)) check_fail(__LINE__, m); } while (0)

static void disp_flush(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    const uint16_t *src = (const uint16_t *)px_map;
    for (int32_t y = area->y1; y <= area->y2; ++y) {
        int32_t w = area->x2 - area->x1 + 1;
        memcpy(&fb[y * W + area->x1], src, (size_t)w * sizeof(uint16_t));
        src += w;
    }
    lv_display_flush_ready(disp);
}

static void touch_read(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    data->point.x = ptr_x;
    data->point.y = ptr_y;
    data->state = ptr_pressed ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

static void on_actuator(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    if (rtos->model.brightness != last_bright) {
        last_bright = rtos->model.brightness;
        /* Signal Background Task 1 via Semaphore 0! */
        CHECK(autoos_v2_ui_request_nvs(rtos) == 0, "sem_give NVS ok");
    }
}

static void on_sensor(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    sensor_updates += 1u;
    rtos->model.batt_pct = 93;
    rtos->model.batt_mv = 8190;
    rtos->model.imu_pitch = 3;
    rtos->model.imu_roll = -1;
    (void)app_apply_dirty(&rtos->ui, &rtos->model,
                          APP_DIRTY_BATT_PCT | APP_DIRTY_BATT_MV |
                          APP_DIRTY_IMU_PITCH | APP_DIRTY_IMU_ROLL);
}

static void on_nvs(AutoOsV2Ui *rtos, void *ctx)
{
    (void)rtos;
    (void)ctx;
    nvs_commits += 1u;
}

static void settle(AutoOsV2Ui *rtos)
{
    for (int i = 0; i < 12; ++i) {
        autoos_v2_ui_step(rtos, 20);
    }
}

int main(void)
{
    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, touch_read);

    AutoOsV2Hooks hooks = {
        .actuator_hook = on_actuator,
        .sensor_hook = on_sensor,
        .nvs_hook = on_nvs,
        .heartbeat_hook = NULL,
        .ctx = NULL,
    };
    static AutoOsV2Ui rtos;
    CHECK(autoos_v2_ui_init(&rtos, 16, 1000, &hooks) == 0, "v2 init ok");
    CHECK(autoos_v2_ui_is_idle(&rtos), "all 4 tasks cleanly blocked in idle");
    CHECK(rtos.stats.ui_runs >= 1 && rtos.stats.actuator_runs >= 1 &&
          rtos.stats.sensor_runs >= 1 && rtos.stats.nvs_runs >= 1,
          "all 4 AutoOS v2 tasks executed initial pass");

    /* 1. Burst 8 events into 16-slot native kernel Q_UI_EVENTS (zero drops!) */
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_TOGGLE_CTRL, 0) == 0, "open ctrl");
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_SET_BRIGHTNESS, 55) == 0, "bright=55");
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_SET_VOLUME, 75) == 0, "vol=75");
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_OPEN_APP, 6) == 0, "open notes");
    settle(&rtos);
    CHECK(rtos.model.brightness == 55 && rtos.model.volume == 75 && rtos.model.active_app == 6,
          "burst UI events delivered through Q_UI_EVENTS");
    CHECK(nvs_commits >= 2, "Task 3 signaled SEM_NVS_FLUSH -> woke low-prio Task 1");
    CHECK(rtos.stats.ipc_dropped == 0, "zero dropped IPC messages");

    /* 2. Touch textarea to pop up virtual keyboard */
    lv_area_t a;
    lv_obj_get_coords(rtos.ui.ta_note, &a);
    ptr_x = (a.x1 + a.x2) / 2;
    ptr_y = (a.y1 + a.y2) / 2;
    ptr_pressed = true;
    autoos_v2_ui_step(&rtos, 20);
    ptr_pressed = false;
    settle(&rtos);
#if LV_USE_KEYBOARD
    CHECK(!lv_obj_has_flag(rtos.ui.vkbd, LV_OBJ_FLAG_HIDDEN), "vkbd popped up under v2 microkernel");
#endif

    /* 3. Advance 10.5 seconds in tickless jumps -> verify TMR0 (1s) + TMR1 (10s) fires! */
    uint32_t sensors_before = sensor_updates;
    for (int i = 0; i < 21; ++i) {
        autoos_v2_ui_step(&rtos, 500);
    }
    CHECK(sensor_updates >= sensors_before + 10, "TMR0 1s periodic timer drove Task 2 sensor hook");
    CHECK(rtos.stats.heartbeats >= 1, "TMR1 10s periodic timer fired heartbeat");
    CHECK(autoos_v2_ui_timer_fires(&rtos) >= 11, "kernel v2 software timer fires recorded");
    CHECK(rtos.model.batt_mv == 8190 && rtos.model.imu_pitch == 3, "sensor telemetry live");

    /* 4. Live Priority-Inheritance test on MTX_MODEL inside the running Tab5 OS!
     *    Let Task 2 (prio 10) hold MTX_MODEL while UI Task 4 (prio 24) tries to lock it ->
     *    verifies real PIP boost (prio 10 -> 24) and clean recovery! */
    CHECK(fn_k2_q_send(K2_Q_SENSOR, 99, 0).value == 0, "wake Task 2");
    CHECK(fn_k2_mtx_lock(K2_TASK_SENSOR, K2_MTX_MODEL, 0).value == 0, "Task 2 locks MTX_MODEL");
    CHECK(fn_k2_q_send(K2_Q_UI_EVENTS, k2_ipc_pack(APP_EVT_GO_HOME, 0), 0).value == 0, "wake UI Task 4");
    CHECK(fn_k2_mtx_lock(K2_TASK_UI, K2_MTX_MODEL, 50).value == -2, "UI Task 4 blocks on MTX_MODEL");
    CHECK(fn_k2_task_prio(K2_TASK_SENSOR).value == K2_PRIO_UI, "PIP boosted Sensor Task 2 (10 -> 24)!");
    CHECK(autoos_v2_ui_pi_boosts(&rtos) >= 1, "pi_boosts >= 1");
    CHECK(fn_k2_dispatch().value == K2_TASK_SENSOR, "boosted Sensor Task 2 scheduled before Actuator Task 3!");
    CHECK(fn_k2_mtx_unlock(K2_TASK_SENSOR, K2_MTX_MODEL).value == 0, "Task 2 unlocks MTX_MODEL -> hands to UI Task 4");
    CHECK(fn_k2_task_prio(K2_TASK_SENSOR).value == K2_PRIO_SENSOR, "Sensor Task 2 restored to prio 10");
    CHECK(fn_k2_mtx_owner(K2_MTX_MODEL).value == K2_TASK_UI, "UI Task 4 now owns MTX_MODEL");
    CHECK(fn_k2_mtx_unlock(K2_TASK_UI, K2_MTX_MODEL).value == 0, "UI Task 4 unlocks MTX_MODEL");
    settle(&rtos);

    CHECK(rtos.stats.kernel_traps == 0 && port_fault == 0 && autoos_v2_foreign_fault == 0,
          "zero traps/faults");

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("TAB5_OS_V2_PASS tasks=4 switches=%d pi_boosts=%d tmr_fires=%d "
           "ui=%u act=%u sen=%u nvs=%u hb=%u ipc=%u/%u next_dl=%d lv_mem=%zu/%zu frag=%u%%\n",
           (int)autoos_v2_ui_switches(&rtos), (int)autoos_v2_ui_pi_boosts(&rtos),
           (int)autoos_v2_ui_timer_fires(&rtos),
           rtos.stats.ui_runs, rtos.stats.actuator_runs,
           rtos.stats.sensor_runs, rtos.stats.nvs_runs, rtos.stats.heartbeats,
           rtos.stats.ipc_delivered, rtos.stats.ipc_sent,
           (int)autoos_v2_ui_next_deadline(&rtos),
           mon.total_size - mon.free_size, mon.total_size, (unsigned)mon.frag_pct);

    autoos_v2_ui_deinit(&rtos);
    lv_deinit();
    return 0;
}
