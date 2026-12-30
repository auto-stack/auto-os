/* AutoOS M5Stack Tab5 Production Firmware Entry Point (ESP32-P4NRW32 + ESP32-C6-MINI-1U).
 *
 * Unifies:
 *  - AutoOS v2 Microkernel (core/kernel_v2.at via a2c: 16 tasks, 8 queues, 8 sem, 8 PI mutex, 8 timers)
 *  - Modular Chinese AutoOS Tab5 Shell (core/tab5_os/tab5_os.at via a2lvgl + Noto Sans CJK SC)
 *  - 5-Task Freestanding Bridge (unified/rtos_ui_bridge_v2.c):
 *      Task 4 (prio 24): UI Render & Event (Q0 cap=16, MTX0)
 *      Task 3 (prio 18): Fast Hardware Actuators (LEDC / ES8388 / PPA / C6 dispatch)
 *      Task 5 (prio 14): ESP32-C6 Wireless Coprocessor Manager (Q4 cap=8, SDIO2, MTX0 w/ PIP)
 *      Task 2 (prio 10): 1s Sensor Telemetry (BMI270 / RX8130CE / INA226 / PSRAM, MTX0 w/ PIP)
 *      Task 1 (prio  4): Background Flash NVS Commit (SEM0) */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "nvs_flash.h"

#include "rtos_ui_bridge_v2.h"
#include "tab5_bsp.h"
#include "tab5_c6_wifi.h"

static const char *TAG = "autoos_tab5";

static AutoOsV2Ui g_rtos;
static tab5_settings_t g_saved_settings;
static tab5_c6_status_t g_c6_snap;
static int32_t g_last_bright = -1;
static int32_t g_last_vol = -1;
static bool g_last_locked = false;
static bool g_last_wifi = false;
static bool g_last_ant = false;
static bool g_last_rot = true;
static int32_t g_last_nvs_saves = 0;
static int32_t g_last_scan_req = 0;
static int32_t g_last_conn_req = 0;
static int32_t g_last_disc_req = 0;

static void tab5_sync_c6_to_model(AutoOsV2Ui *rtos)
{
    tab5_c6_wifi_get_status(&g_c6_snap);
    rtos->model.wifi_link_status = g_c6_snap.link_status;
    rtos->model.wifi_ip = g_c6_snap.ip_str;
    rtos->model.wifi_status_msg = g_c6_snap.status_msg;
    if (g_c6_snap.connected) {
        rtos->model.wifi_state = 3;
        rtos->model.wifi_rssi = g_c6_snap.rssi_dbm;
    } else if (!g_c6_snap.powered) {
        rtos->model.wifi_state = 0;
    }
    (void)app_apply_dirty(&rtos->ui, &rtos->model, APP_DIRTY_ALL);
}

/* Task 3 (prio 18): Fast Hardware Actuators + dispatches Q_WIFI_REQ (Task 5) & SEM_NVS_FLUSH (Task 1). */
static void tab5_task3_actuators(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    if (rtos->model.locked != g_last_locked || rtos->model.brightness != g_last_bright) {
        g_last_locked = rtos->model.locked;
        g_last_bright = rtos->model.brightness;
        tab5_bsp_set_backlight(g_last_locked ? 0u : (uint8_t)g_last_bright);
    }
    if (rtos->model.volume != g_last_vol) {
        g_last_vol = rtos->model.volume;
        tab5_bsp_set_volume((uint8_t)g_last_vol);
    }
    if (rtos->model.auto_rotate != g_last_rot) {
        g_last_rot = rtos->model.auto_rotate;
        tab5_bsp_set_auto_rotate(g_last_rot);
    }
    if (rtos->model.wifi_ext_ant != g_last_ant) {
        g_last_ant = rtos->model.wifi_ext_ant;
        (void)autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_ANT_CHANGE);
    }
    if (rtos->model.wifi_on != g_last_wifi) {
        g_last_wifi = rtos->model.wifi_on;
        (void)autoos_v2_ui_wifi_cmd(rtos, g_last_wifi ? K2_WIFI_CMD_POWER_ON : K2_WIFI_CMD_POWER_OFF);
    }
    if (rtos->model.wifi_scan_req != g_last_scan_req) {
        g_last_scan_req = rtos->model.wifi_scan_req;
        (void)autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_SCAN);
    }
    if (rtos->model.wifi_conn_req != g_last_conn_req) {
        g_last_conn_req = rtos->model.wifi_conn_req;
        (void)autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_CONNECT);
    }
    if (rtos->model.wifi_disc_req != g_last_disc_req) {
        g_last_disc_req = rtos->model.wifi_disc_req;
        (void)autoos_v2_ui_wifi_cmd(rtos, K2_WIFI_CMD_DISCONNECT);
    }

    bool is_sol = (rtos->model.theme_name && strcmp(rtos->model.theme_name, "Solarized") == 0);
    const char *cur_ssid = rtos->model.wifi_target_ssid ? rtos->model.wifi_target_ssid : "";
    bool changed = (rtos->model.dark_mode != g_saved_settings.dark_mode) ||
                   (is_sol != g_saved_settings.solarized) ||
                   (rtos->model.auto_rotate != g_saved_settings.auto_rotate) ||
                   (rtos->model.wifi_on != g_saved_settings.wifi_on) ||
                   (rtos->model.wifi_ext_ant != g_saved_settings.wifi_ext_ant) ||
                   (rtos->model.active_app != g_saved_settings.active_app) ||
                   ((uint8_t)rtos->model.brightness != g_saved_settings.backlight_pct) ||
                   ((uint8_t)rtos->model.volume != g_saved_settings.volume_pct) ||
                   (strncmp(cur_ssid, g_saved_settings.wifi_ssid, sizeof(g_saved_settings.wifi_ssid) - 1u) != 0) ||
                   (rtos->model.nvs_saves != g_last_nvs_saves);
    if (changed) {
        g_saved_settings.dark_mode = rtos->model.dark_mode;
        g_saved_settings.solarized = is_sol;
        g_saved_settings.auto_rotate = rtos->model.auto_rotate;
        g_saved_settings.wifi_on = rtos->model.wifi_on;
        g_saved_settings.wifi_ext_ant = rtos->model.wifi_ext_ant;
        g_saved_settings.active_app = rtos->model.active_app;
        g_saved_settings.backlight_pct = (uint8_t)rtos->model.brightness;
        g_saved_settings.volume_pct = (uint8_t)rtos->model.volume;
        strncpy(g_saved_settings.wifi_ssid, cur_ssid, sizeof(g_saved_settings.wifi_ssid) - 1u);
        g_saved_settings.wifi_ssid[sizeof(g_saved_settings.wifi_ssid) - 1u] = '\0';
        g_last_nvs_saves = rtos->model.nvs_saves;
        (void)autoos_v2_ui_request_nvs(rtos);
    }
}

/* Task 5 (prio 14, woken by Q_WIFI_REQ under MTX_MODEL w/ PIP): ESP32-C6 SDIO2 Wireless Manager. */
static void tab5_task5_wifi(AutoOsV2Ui *rtos, int32_t cmd, void *ctx)
{
    (void)ctx;
    if (cmd == K2_WIFI_CMD_POWER_ON) {
        (void)tab5_c6_wifi_power(true);
    } else if (cmd == K2_WIFI_CMD_POWER_OFF) {
        (void)tab5_c6_wifi_power(false);
    } else if (cmd == K2_WIFI_CMD_ANT_CHANGE) {
        tab5_c6_wifi_set_antenna(rtos->model.wifi_ext_ant);
    } else if (cmd == K2_WIFI_CMD_SCAN) {
        (void)tab5_c6_wifi_scan();
    } else if (cmd == K2_WIFI_CMD_CONNECT) {
        (void)tab5_c6_wifi_connect(rtos->model.wifi_target_ssid, rtos->model.wifi_password);
    } else if (cmd == K2_WIFI_CMD_DISCONNECT) {
        (void)tab5_c6_wifi_disconnect();
    }
    tab5_sync_c6_to_model(rtos);
}

/* Task 2 (prio 10, woken by TMR0 1000ms under MTX_MODEL): poll I2C0 sensors + PSRAM. */
static void tab5_task2_sensors(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    uint32_t dirty = 0u;
    tab5_sensors_t s;
    tab5_bsp_poll_sensors(&s);

    if (s.rtc_valid) {
        rtos->model.clock_hh = s.hh;
        rtos->model.clock_mm = s.mm;
        rtos->model.clock_ss = s.ss;
        dirty |= APP_DIRTY_CLOCK_HH | APP_DIRTY_CLOCK_MM | APP_DIRTY_CLOCK_SS;
    }
    if (s.batt_valid) {
        rtos->model.batt_mv = s.batt_mv;
        rtos->model.batt_pct = s.batt_pct;
        dirty |= APP_DIRTY_BATT_MV | APP_DIRTY_BATT_PCT;
    }
    if (s.imu_valid) {
        rtos->model.imu_pitch = s.pitch_deg;
        rtos->model.imu_roll = s.roll_deg;
        dirty |= APP_DIRTY_IMU_PITCH | APP_DIRTY_IMU_ROLL;
    }

    size_t psram_total = heap_caps_get_total_size(MALLOC_CAP_SPIRAM);
    size_t psram_free = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
    if (psram_total > 0u) {
        int32_t pct = (int32_t)((psram_free * 100u) / psram_total);
        if (pct != rtos->model.ram_pct) {
            rtos->model.ram_pct = pct;
            dirty |= APP_DIRTY_RAM_PCT;
        }
    }
    if (dirty != 0u) {
        (void)app_apply_dirty(&rtos->ui, &rtos->model, dirty);
    }
}

/* Task 1 (prio 4, woken by SEM_NVS_FLUSH): non-blocking background NVS Flash commit. */
static void tab5_task1_nvs(AutoOsV2Ui *rtos, void *ctx)
{
    (void)rtos;
    (void)ctx;
    tab5_nvs_save_settings(&g_saved_settings);
}

/* 10-second Software Timer 1 telemetry callback over USB Serial/JTAG. */
static void tab5_heartbeat_log(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    ESP_LOGI(TAG, "AutoOS-v2 sw=%d pip=%d tmr=%d t4=%d t3=%d t5=%d t2=%d t1=%d ipc=%u lv_mem=%zu/%zu psram=%zu",
             (int)autoos_v2_ui_switches(rtos),
             (int)autoos_v2_ui_pi_boosts(rtos),
             (int)autoos_v2_ui_timer_fires(rtos),
             (int)autoos_v2_ui_task_wakes(rtos, K2_TASK_UI),
             (int)autoos_v2_ui_task_wakes(rtos, K2_TASK_ACTUATOR),
             (int)autoos_v2_ui_task_wakes(rtos, K2_TASK_WIFI),
             (int)autoos_v2_ui_task_wakes(rtos, K2_TASK_SENSOR),
             (int)autoos_v2_ui_task_wakes(rtos, K2_TASK_NVS),
             (unsigned)rtos->stats.ipc_delivered,
             mon.total_size - mon.free_size, mon.total_size,
             heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
}

/* Interactive USB Serial/JTAG bring-up diagnostic console task (low priority).
 * Commands:
 *   help | scan | bar | hbar | ui | rot | bl <10..100> | vol <0..100> |
 *   wifi on|off|probe|scan|status | ant int|ext | info | reboot */
static void tab5_diag_console_task(void *arg)
{
    (void)arg;
    char line[64];
    ESP_LOGI(TAG, "Bring-up console ready. Type 'help' for live hardware & C6 Wi-Fi diagnostics.");
    for (;;) {
        if (!fgets(line, sizeof(line), stdin)) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        size_t n = strlen(line);
        while (n > 0 && (line[n - 1] == '\r' || line[n - 1] == '\n' || line[n - 1] == ' ')) {
            line[--n] = '\0';
        }
        if (n == 0) continue;

        if (strcmp(line, "help") == 0) {
            printf("Tab5 Bring-up CLI:\n"
                   "  scan | bar | hbar | ui | rot | bl <10..100> | vol <0..100>\n"
                   "  wifi on | wifi off | wifi probe | wifi scan | wifi status | ant int | ant ext\n"
                   "  info | reboot\n");
        } else if (strcmp(line, "scan") == 0) {
            (void)tab5_bsp_i2c_scan();
        } else if (strcmp(line, "bar") == 0) {
            (void)tab5_bsp_set_test_pattern(1);
        } else if (strcmp(line, "hbar") == 0) {
            (void)tab5_bsp_set_test_pattern(2);
        } else if (strcmp(line, "ui") == 0) {
            (void)tab5_bsp_set_test_pattern(0);
        } else if (strcmp(line, "rot") == 0) {
            tab5_bsp_toggle_orientation();
        } else if (strncmp(line, "bl ", 3) == 0) {
            int v = atoi(line + 3);
            if (v < 0) v = 0;
            if (v > 100) v = 100;
            tab5_bsp_set_backlight((uint8_t)v);
            (void)autoos_v2_ui_post(&g_rtos, APP_EVT_SET_BRIGHTNESS, v);
        } else if (strncmp(line, "vol ", 4) == 0) {
            int v = atoi(line + 4);
            if (v < 0) v = 0;
            if (v > 100) v = 100;
            tab5_bsp_set_volume((uint8_t)v);
            (void)autoos_v2_ui_post(&g_rtos, APP_EVT_SET_VOLUME, v);
        } else if (strcmp(line, "wifi on") == 0) {
            (void)tab5_c6_wifi_power(true);
            tab5_c6_wifi_log_status();
        } else if (strcmp(line, "wifi off") == 0) {
            (void)tab5_c6_wifi_power(false);
            tab5_c6_wifi_log_status();
        } else if (strcmp(line, "wifi probe") == 0) {
            (void)tab5_c6_wifi_probe();
            tab5_c6_wifi_log_status();
        } else if (strcmp(line, "wifi scan") == 0) {
            (void)tab5_c6_wifi_scan();
            tab5_c6_wifi_log_status();
        } else if (strcmp(line, "wifi status") == 0) {
            tab5_c6_wifi_log_status();
        } else if (strcmp(line, "ant int") == 0) {
            tab5_c6_wifi_set_antenna(false);
        } else if (strcmp(line, "ant ext") == 0) {
            tab5_c6_wifi_set_antenna(true);
        } else if (strcmp(line, "info") == 0) {
            tab5_heartbeat_log(&g_rtos, NULL);
            tab5_c6_wifi_log_status();
        } else if (strcmp(line, "reboot") == 0) {
            esp_restart();
        } else {
            printf("Unknown cmd '%s' (type 'help')\n", line);
        }
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "=== AutoOS v2 Microkernel Tab5 Boot (5-Task RTOS + CJK + C6 SDIO2 + Multi-BSP) ===");

    esp_err_t nvs_err = nvs_flash_init();
    if (nvs_err == ESP_ERR_NVS_NO_FREE_PAGES || nvs_err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        nvs_err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(nvs_err);
    tab5_nvs_load_settings(&g_saved_settings);

    tab5_hw_info_t hw = { 0 };
    esp_err_t bsp_err = tab5_bsp_init(&hw);
    ESP_LOGI(TAG, "BSP=%s panel=%d touch=0x%02x ioe=%d/%d bmi270=%d rx8130=%d ina226=%d es8388=%d ppa=%d",
             esp_err_to_name(bsp_err), (int)hw.panel_rev, (unsigned)hw.touch_addr,
             (int)hw.has_pi4ioe1, (int)hw.has_pi4ioe2, (int)hw.has_bmi270,
             (int)hw.has_rx8130, (int)hw.has_ina226, (int)hw.has_es8388, (int)hw.ppa_ready);

    lv_init();
    (void)tab5_bsp_lvgl_display_create();
    (void)tab5_bsp_lvgl_touch_create();

    AutoOsV2Hooks hooks = {
        .actuator_hook = tab5_task3_actuators,
        .wifi_hook = tab5_task5_wifi,
        .sensor_hook = tab5_task2_sensors,
        .nvs_hook = tab5_task1_nvs,
        .heartbeat_hook = tab5_heartbeat_log,
        .ctx = NULL,
    };
    int32_t rc = autoos_v2_ui_init(&g_rtos, 16, 1000, &hooks);
    if (rc != 0) {
        ESP_LOGE(TAG, "autoos_v2_ui_init failed: %d", (int)rc);
    }

    /* Restore persisted NVS preferences via AutoOS v2 Q_UI_EVENTS (16-slot native FIFO) */
    (void)autoos_v2_ui_post(&g_rtos, APP_EVT_SET_BRIGHTNESS, g_saved_settings.backlight_pct);
    (void)autoos_v2_ui_post(&g_rtos, APP_EVT_SET_VOLUME, g_saved_settings.volume_pct);
    if (g_saved_settings.dark_mode != g_rtos.model.dark_mode) {
        (void)autoos_v2_ui_post(&g_rtos, APP_EVT_TOGGLE_THEME, 0);
    }
    if (g_saved_settings.solarized) {
        (void)autoos_v2_ui_post(&g_rtos, APP_EVT_CYCLE_PALETTE, 0);
    }
    if (g_saved_settings.auto_rotate != g_rtos.model.auto_rotate) {
        (void)autoos_v2_ui_post(&g_rtos, APP_EVT_TOGGLE_AUTO_ROTATE, 0);
    }
    if (g_saved_settings.wifi_ext_ant != g_rtos.model.wifi_ext_ant) {
        (void)autoos_v2_ui_post(&g_rtos, APP_EVT_TOGGLE_WIFI_ANT, 0);
    }
    if (g_saved_settings.wifi_ssid[0] != '\0') {
        (void)autoos_v2_ui_post_str(&g_rtos, APP_EVT_WIFI_SSID_CHANGED, g_saved_settings.wifi_ssid);
    }
    if (g_saved_settings.wifi_on != g_rtos.model.wifi_on) {
        (void)autoos_v2_ui_post(&g_rtos, APP_EVT_TOGGLE_WIFI, 0);
    }
    if (g_saved_settings.active_app != 0) {
        (void)autoos_v2_ui_post(&g_rtos, APP_EVT_OPEN_APP, g_saved_settings.active_app);
    }
    (void)autoos_v2_ui_step(&g_rtos, 16);

    tab5_bsp_set_volume(g_saved_settings.volume_pct);
    tab5_bsp_set_auto_rotate(g_saved_settings.auto_rotate);
    tab5_bsp_set_backlight(g_saved_settings.backlight_pct);
    g_last_bright = g_saved_settings.backlight_pct;
    g_last_vol = g_saved_settings.volume_pct;
    g_last_rot = g_saved_settings.auto_rotate;

    ESP_LOGI(TAG, "AutoOS v2 5-Task Tab5 OS live (bl=%u%% vol=%u%% wifi=%d next_dl=%dms)",
             (unsigned)g_saved_settings.backlight_pct, (unsigned)g_saved_settings.volume_pct,
             (int)g_saved_settings.wifi_on, (int)autoos_v2_ui_next_deadline(&g_rtos));

    /* Launch low-priority USB Serial/JTAG bring-up diagnostic CLI task. */
    (void)xTaskCreate(tab5_diag_console_task, "tab5_diag", 4096, NULL, 1, NULL);

    int64_t last_us = esp_timer_get_time();
    for (;;) {
        int64_t now_us = esp_timer_get_time();
        uint32_t dt_ms = (uint32_t)((now_us - last_us) / 1000LL);
        if (dt_ms > 0u) {
            last_us += (int64_t)dt_ms * 1000LL;
            if (dt_ms > 500u) {
                dt_ms = 500u;
            }
            (void)autoos_v2_ui_step(&g_rtos, dt_ms);
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}
