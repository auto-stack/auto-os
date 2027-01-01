/* End-to-End Host Simulator for AutoOS v2 5-Task Microkernel + Chinese Tab5 OS Shell.
 *
 * Verifies:
 *  - All 5 AutoOS v2 tasks (UI prio 24, Actuator prio 18, Wi-Fi prio 14, Sensor prio 10, NVS prio 4)
 *  - 16-slot native IPC queue burst delivery (zero drops)
 *  - Task 5 ESP32-C6 Wi-Fi manager (Q_WIFI_REQ): power on, scan, AP pick, password input, connect
 *  - Software timer 0 (1000ms) waking Sensor Task 2 + Software timer 1 (10000ms) heartbeat
 *  - Semaphore 0 waking Background NVS Task 1 on settings change
 *  - Priority Inheritance Mutex 0 preventing priority inversion when UI Task 4 contends
 *  - Real touch interactions: Control Center, Virtual Keyboard popup, Wi-Fi Settings, Lock/Wake */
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
static bool last_wifi_on = false;
static int32_t last_scan_req = 0;
static int32_t last_conn_req = 0;
static int32_t last_disc_req = 0;
static uint32_t nvs_commits = 0;
static uint32_t sensor_updates = 0;
static uint32_t wifi_cmds_handled = 0;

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

static void dump_ppm(const char *path)
{
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P6\n%d %d\n255\n", W, H);
    for (int i = 0; i < W * H; ++i) {
        uint16_t p = fb[i];
        uint8_t rgb[3] = {
            (uint8_t)(((p >> 11) & 0x1fu) * 255u / 31u),
            (uint8_t)(((p >> 5) & 0x3fu) * 255u / 63u),
            (uint8_t)((p & 0x1fu) * 255u / 31u),
        };
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
}

static void on_actuator(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    if (rtos->model.brightness != last_bright) {
        last_bright = rtos->model.brightness;
        CHECK(autoos_v2_ui_request_nvs(rtos) == 0, "sem_give NVS ok");
    }
    if (rtos->model.wifi_on != last_wifi_on) {
        last_wifi_on = rtos->model.wifi_on;
        CHECK(autoos_v2_ui_wifi_cmd(rtos, last_wifi_on ? K2_WIFI_CMD_POWER_ON : K2_WIFI_CMD_POWER_OFF) == 0,
              "q_wifi power cmd ok");
    }
    if (rtos->model.wifi_scan_req != last_scan_req) {
        last_scan_req = rtos->model.wifi_scan_req;
        CHECK(autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_SCAN) == 0, "q_wifi scan cmd ok");
    }
    if (rtos->model.wifi_conn_req != last_conn_req) {
        last_conn_req = rtos->model.wifi_conn_req;
        CHECK(autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_CONNECT) == 0, "q_wifi connect cmd ok");
    }
    if (rtos->model.wifi_disc_req != last_disc_req) {
        last_disc_req = rtos->model.wifi_disc_req;
        CHECK(autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_DISCONNECT) == 0, "q_wifi disconnect cmd ok");
    }
}

static void on_wifi(AutoOsV2Ui *rtos, int32_t cmd, void *ctx)
{
    (void)ctx;
    wifi_cmds_handled += 1u;
    if (cmd == K2_WIFI_CMD_POWER_ON) {
        rtos->model.wifi_link_status = "SDIO2 就绪";
        rtos->model.wifi_status_msg = "ESP32-C6 SDIO2 握手成功 (Vendor 0x0092)";
    } else if (cmd == K2_WIFI_CMD_POWER_OFF) {
        rtos->model.wifi_state = 0;
        rtos->model.wifi_link_status = "已关闭";
        rtos->model.wifi_ip = "未分配";
    } else if (cmd == K2_WIFI_CMD_SCAN) {
        rtos->model.wifi_ssids[0] = "AutoOS-Lab-5G";
        rtos->model.wifi_rssis[0] = -42;
        rtos->model.wifi_ssids[1] = "M5Stack-Tab5-WiFi6";
        rtos->model.wifi_rssis[1] = -51;
        rtos->model.wifi_link_status = "扫描完成";
        rtos->model.wifi_status_msg = "已发现 4 个周边热点 (ESP32-C6 Wi-Fi 6)";
    } else if (cmd == K2_WIFI_CMD_CONNECT) {
        rtos->model.wifi_state = 3;
        rtos->model.wifi_rssi = -44;
        rtos->model.wifi_link_status = "已连接";
        rtos->model.wifi_ip = "192.168.5.105";
        rtos->model.wifi_status_msg = "ESP32-C6 已连接热点并获取 DHCP 地址";
    } else if (cmd == K2_WIFI_CMD_DISCONNECT) {
        rtos->model.wifi_state = 0;
        rtos->model.wifi_link_status = "已断开";
        rtos->model.wifi_ip = "未分配";
    }
    (void)app_apply_dirty(&rtos->ui, &rtos->model, APP_DIRTY_ALL);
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

int main(int argc, char **argv)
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
        .wifi_hook = on_wifi,
        .sensor_hook = on_sensor,
        .nvs_hook = on_nvs,
        .heartbeat_hook = NULL,
        .ctx = NULL,
    };
    static AutoOsV2Ui rtos;
    CHECK(autoos_v2_ui_init(&rtos, 16, 1000, &hooks) == 0, "v2 init ok");
    CHECK(autoos_v2_ui_is_idle(&rtos), "all 5 tasks cleanly blocked in idle");
    CHECK(rtos.stats.ui_runs >= 1 && rtos.stats.actuator_runs >= 1 &&
          rtos.stats.wifi_runs >= 1 && rtos.stats.sensor_runs >= 1 && rtos.stats.nvs_runs >= 1,
          "all 5 AutoOS v2 tasks executed initial pass");

    /* 1. Burst events into 16-slot native kernel Q_UI_EVENTS (zero drops!) */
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
    lv_obj_add_flag(rtos.ui.vkbd, LV_OBJ_FLAG_HIDDEN);
#endif

    /* 3. Exercise Task 5 (ESP32-C6 Wi-Fi manager) via Settings -> Wi-Fi tab! */
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_OPEN_WIFI_SETTINGS, 0) == 0, "open wifi settings");
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_WIFI_SCAN, 0) == 0, "wifi scan");
    settle(&rtos);
    CHECK(rtos.model.active_app == 7 && rtos.model.settings_tab == 1,
          "first wake event APP_EVT_OPEN_WIFI_SETTINGS opened Wi-Fi settings tab");
    CHECK(wifi_cmds_handled >= 2, "Task 5 processed POWER_ON + SCAN commands");
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_WIFI_PICK, 1) == 0, "pick AP #1");
    CHECK(autoos_v2_ui_post_str(&rtos, APP_EVT_WIFI_PASS_CHANGED, "tab5-secret-2026") == 0, "set pass");
    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_WIFI_CONNECT, 0) == 0, "wifi connect");
    settle(&rtos);
    CHECK(rtos.model.wifi_state == 3 && strcmp(rtos.model.wifi_ip, "192.168.5.105") == 0,
          "Task 5 connected Wi-Fi and updated model IP");
    CHECK(strcmp(rtos.model.wifi_password, "tab5-secret-2026") == 0,
          "freestanding string buffer stored Wi-Fi password");
    if (argc >= 2 && argv[1][0] != '\0') {
        dump_ppm(argv[1]);
    }

    /* 4. Advance 10.5 seconds in tickless jumps -> verify TMR0 (1s) + TMR1 (10s) fires! */
    uint32_t sensors_before = sensor_updates;
    for (int i = 0; i < 21; ++i) {
        autoos_v2_ui_step(&rtos, 500);
    }
    CHECK(sensor_updates >= sensors_before + 10, "TMR0 1s periodic timer drove Task 2 sensor hook");
    CHECK(rtos.stats.heartbeats >= 1, "TMR1 10s periodic timer fired heartbeat");
    CHECK(autoos_v2_ui_timer_fires(&rtos) >= 11, "kernel v2 software timer fires recorded");
    CHECK(rtos.model.batt_mv == 8190 && rtos.model.imu_pitch == 3, "sensor telemetry live");

    /* 5. Live Priority-Inheritance test on MTX_MODEL inside the running Tab5 OS!
     *    Let Task 2 (prio 10) hold MTX_MODEL while UI Task 4 (prio 24) tries to lock it ->
     *    verifies real PIP boost (prio 10 -> 24) and clean recovery! */
    CHECK(fn_k2_q_send(K2_Q_SENSOR, 99, 0).value == 0, "wake Task 2");
    CHECK(fn_k2_mtx_lock(K2_TASK_SENSOR, K2_MTX_MODEL, 0).value == 0, "Task 2 locks MTX_MODEL");
    CHECK(fn_k2_q_send(K2_Q_UI_EVENTS, k2_ipc_pack(APP_EVT_GO_HOME, 0), 0).value == 0, "wake UI Task 4");
    CHECK(fn_k2_mtx_lock(K2_TASK_UI, K2_MTX_MODEL, 50).value == -2, "UI Task 4 blocks on MTX_MODEL");
    CHECK(fn_k2_task_prio(K2_TASK_SENSOR).value == K2_PRIO_UI, "PIP boosted Sensor Task 2 (10 -> 24)!");
    CHECK(autoos_v2_ui_pi_boosts(&rtos) >= 1, "pi_boosts >= 1");
    CHECK(fn_k2_dispatch().value == K2_TASK_SENSOR, "boosted Sensor Task 2 scheduled before Actuator/WiFi!");
    CHECK(fn_k2_mtx_unlock(K2_TASK_SENSOR, K2_MTX_MODEL).value == 0, "Task 2 unlocks MTX_MODEL -> hands to UI Task 4");
    CHECK(fn_k2_task_prio(K2_TASK_SENSOR).value == K2_PRIO_SENSOR, "Sensor Task 2 restored to prio 10");
    CHECK(fn_k2_mtx_owner(K2_MTX_MODEL).value == K2_TASK_UI, "UI Task 4 now owns MTX_MODEL");
    CHECK(fn_k2_mtx_unlock(K2_TASK_UI, K2_MTX_MODEL).value == 0, "UI Task 4 unlocks MTX_MODEL");
    settle(&rtos);

    CHECK(rtos.stats.kernel_traps == 0 && port_fault == 0 && autoos_v2_foreign_fault == 0,
          "zero traps/faults");
    CHECK(rtos.stats.exec_polls >= 100u && rtos.stats.sensor_cring_events >= 11u &&
          rtos.stats.rpc_frames_sent >= 4u && rtos.stats.rpc_frames_ok >= 4u &&
          rtos.wifi_rpc.crc_errors == 0u,
          "AK-02 unified ak_executor_t + ak_cring_t + ak_xcore_rpc active");

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("TAB5_OS_V2_PASS tasks=5 switches=%d pi_boosts=%d tmr_fires=%d "
           "ui=%u act=%u wifi=%u sen=%u nvs=%u hb=%u ipc=%u/%u "
           "exec_polls=%u cring=%u rpc=%u/%u next_dl=%d lv_mem=%zu/%zu frag=%u%%\n",
           (int)autoos_v2_ui_switches(&rtos), (int)autoos_v2_ui_pi_boosts(&rtos),
           (int)autoos_v2_ui_timer_fires(&rtos),
           rtos.stats.ui_runs, rtos.stats.actuator_runs, rtos.stats.wifi_runs,
           rtos.stats.sensor_runs, rtos.stats.nvs_runs, rtos.stats.heartbeats,
           rtos.stats.ipc_delivered, rtos.stats.ipc_sent,
           rtos.stats.exec_polls, rtos.stats.sensor_cring_events,
           rtos.stats.rpc_frames_ok, rtos.stats.rpc_frames_sent,
           (int)autoos_v2_ui_next_deadline(&rtos),
           mon.total_size - mon.free_size, mon.total_size, (unsigned)mon.frag_pct);

    autoos_v2_ui_deinit(&rtos);
    lv_deinit();
    return 0;
}
