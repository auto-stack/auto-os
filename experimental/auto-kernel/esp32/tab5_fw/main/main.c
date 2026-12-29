/* AutoOS M5Stack Tab5 Production Firmware Entry Point (ESP32-P4NRW32).
 *
 * Unifies:
 *  - AutoOS RTOS Kernel (core/kernel.at via a2c -> generated.c)
 *  - Modular Chinese AutoOS Tab5 Shell (core/tab5_os/tab5_os.at via a2lvgl + Noto Sans CJK SC)
 *  - Touch Virtual Keyboard (lv_keyboard) + Smooth View Animations (lv_anim_t)
 *  - Freestanding Multi-Task Bridge (unified/rtos_ui_bridge.c)
 *  - Full Tab5 BSP (MIPI-DSI + PPA + PI4IOE + GT911/ST7123 + BMI270 + RX8130CE + INA226 + ES8388 + LEDC + NVS) */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "nvs_flash.h"

#include "rtos_ui_bridge.h"
#include "tab5_bsp.h"

static const char *TAG = "autoos_tab5";

static AutoOsRtosUi g_rtos;
static tab5_settings_t g_saved_settings;
static uint32_t g_bg_ticks = 0;
static int32_t g_last_bright = -1;
static int32_t g_last_vol = -1;
static bool g_last_locked = false;
static bool g_last_wifi = false;
static bool g_last_rot = true;
static int32_t g_last_nvs_saves = 0;

/* Low-priority Task 1 (prio 2, 100ms fn_sleep) background hook:
 * - Syncs Control Center / Settings changes to live hardware (LEDC, ES8388, PPA, C6 rail, NVS)
 * - Polls onboard RX8130CE RTC, INA226 Battery Monitor, BMI270 IMU, and PSRAM every 1s
 * - Emits 10-second RTOS & LVGL health telemetry over USB Serial/JTAG. */
static void tab5_bg_task1(AutoOsRtosUi *rtos, void *ctx)
{
    (void)ctx;
    g_bg_ticks += 1u;

    /* 1. Apply live hardware actuator changes from UI Control Center & Settings. */
    if (rtos->model.locked != g_last_locked || rtos->model.brightness != g_last_bright) {
        g_last_locked = rtos->model.locked;
        g_last_bright = rtos->model.brightness;
        tab5_bsp_set_backlight(g_last_locked ? 0u : (uint8_t)g_last_bright);
    }
    if (rtos->model.volume != g_last_vol) {
        g_last_vol = rtos->model.volume;
        tab5_bsp_set_volume((uint8_t)g_last_vol);
    }
    if (rtos->model.wifi_on != g_last_wifi) {
        g_last_wifi = rtos->model.wifi_on;
        tab5_bsp_set_wifi_power(g_last_wifi);
    }
    if (rtos->model.auto_rotate != g_last_rot) {
        g_last_rot = rtos->model.auto_rotate;
        tab5_bsp_set_auto_rotate(g_last_rot);
    }

    /* 2. Persist settings to NVS on manual save button or setting drift. */
    bool is_sol = (rtos->model.theme_name && strcmp(rtos->model.theme_name, "Solarized") == 0);
    bool changed = (rtos->model.dark_mode != g_saved_settings.dark_mode) ||
                   (is_sol != g_saved_settings.solarized) ||
                   (rtos->model.auto_rotate != g_saved_settings.auto_rotate) ||
                   (rtos->model.active_app != g_saved_settings.active_app) ||
                   ((uint8_t)rtos->model.brightness != g_saved_settings.backlight_pct) ||
                   ((uint8_t)rtos->model.volume != g_saved_settings.volume_pct) ||
                   (rtos->model.nvs_saves != g_last_nvs_saves);
    if (changed) {
        g_saved_settings.dark_mode = rtos->model.dark_mode;
        g_saved_settings.solarized = is_sol;
        g_saved_settings.auto_rotate = rtos->model.auto_rotate;
        g_saved_settings.active_app = rtos->model.active_app;
        g_saved_settings.backlight_pct = (uint8_t)rtos->model.brightness;
        g_saved_settings.volume_pct = (uint8_t)rtos->model.volume;
        g_last_nvs_saves = rtos->model.nvs_saves;
        tab5_nvs_save_settings(&g_saved_settings);
    }

    /* 3. Poll hardware sensors + PSRAM every 1 second. */
    if ((g_bg_ticks % 10u) == 0u) {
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

    /* 4. Periodic 10-second RTOS/LVGL telemetry log. */
    if ((g_bg_ticks % 100u) == 0u) {
        lv_mem_monitor_t mon;
        lv_mem_monitor(&mon);
        ESP_LOGI(TAG, "RTOS t2_wakes=%d t1_wakes=%d ipc=%u idle=%u traps=%u lv_mem=%zu/%zu psram_free=%zu",
                 (int)autoos_rtos_ui_task_wakes(rtos, AUTOOS_TASK_UI),
                 (int)autoos_rtos_ui_task_wakes(rtos, AUTOOS_TASK_BG),
                 (unsigned)rtos->stats.ipc_delivered,
                 (unsigned)rtos->stats.idle_entries,
                 (unsigned)rtos->stats.kernel_traps,
                 mon.total_size - mon.free_size, mon.total_size,
                 heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "=== AutoOS Tab5 OS Shell Boot (ESP32-P4 + CJK + Keyboard + Anim + Multi-BSP) ===");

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

    int32_t rc = autoos_rtos_ui_init(&g_rtos, 16, 100, tab5_bg_task1, NULL);
    if (rc != 0) {
        ESP_LOGE(TAG, "autoos_rtos_ui_init failed: %d", (int)rc);
    }

    /* Restore persisted NVS user preferences via AutoOS kernel IPC! */
    (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_SET_BRIGHTNESS, g_saved_settings.backlight_pct);
    (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_SET_VOLUME, g_saved_settings.volume_pct);
    if (g_saved_settings.dark_mode != g_rtos.model.dark_mode) {
        (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_TOGGLE_THEME, 0);
    }
    if (g_saved_settings.solarized) {
        (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_CYCLE_PALETTE, 0);
    }
    if (g_saved_settings.auto_rotate != g_rtos.model.auto_rotate) {
        (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_TOGGLE_AUTO_ROTATE, 0);
    }
    if (g_saved_settings.active_app != 0) {
        (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_OPEN_APP, g_saved_settings.active_app);
    }
    (void)autoos_rtos_ui_step(&g_rtos, 16);

    tab5_bsp_set_volume(g_saved_settings.volume_pct);
    tab5_bsp_set_auto_rotate(g_saved_settings.auto_rotate);
    tab5_bsp_set_backlight(g_saved_settings.backlight_pct);
    g_last_bright = g_saved_settings.backlight_pct;
    g_last_vol = g_saved_settings.volume_pct;
    g_last_rot = g_saved_settings.auto_rotate;

    ESP_LOGI(TAG, "AutoOS Tab5 Chinese OS Shell live (bl=%u%% vol=%u%%)",
             (unsigned)g_saved_settings.backlight_pct, (unsigned)g_saved_settings.volume_pct);

    int64_t last_us = esp_timer_get_time();
    for (;;) {
        int64_t now_us = esp_timer_get_time();
        uint32_t dt_ms = (uint32_t)((now_us - last_us) / 1000LL);
        if (dt_ms > 0u) {
            last_us += (int64_t)dt_ms * 1000LL;
            if (dt_ms > 500u) {
                dt_ms = 500u;
            }
            (void)autoos_rtos_ui_step(&g_rtos, dt_ms);
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}
