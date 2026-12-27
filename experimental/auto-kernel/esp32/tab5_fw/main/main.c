/* AutoOS M5Stack Tab5 Ready-to-Flash Firmware Entry Point (ESP32-P4NRW32).
 *
 * Unifies:
 *  - AutoOS RTOS Kernel (core/kernel.at via a2c -> generated.c)
 *  - AutoUI 6-App Tab5 Suite (core/tab5_suite.at via a2lvgl -> app_gen.c)
 *  - Freestanding Multi-Task Bridge (unified/rtos_ui_bridge.c)
 *  - Real M5Stack Tab5 BSP (MIPI-DSI + PPA 90-deg + PI4IOE + GT911/ST7123 + LEDC + NVS) */
#include <stdint.h>
#include <stdio.h>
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

/* Low-priority Task 1 (prio 2, 100ms fn_sleep) background hook:
 * Persists UI theme / active app changes to NVS and prints 10s telemetry. */
static void tab5_bg_task1(AutoOsRtosUi *rtos, void *ctx)
{
    (void)ctx;
    g_bg_ticks += 1u;

    if (rtos->model.dark_mode != g_saved_settings.dark_mode ||
        rtos->model.active_app != g_saved_settings.active_app) {
        g_saved_settings.dark_mode = rtos->model.dark_mode;
        g_saved_settings.active_app = rtos->model.active_app;
        tab5_nvs_save_settings(&g_saved_settings);
        ESP_LOGI(TAG, "NVS saved: dark_mode=%d active_app=%d",
                 (int)g_saved_settings.dark_mode, (int)g_saved_settings.active_app);
    }

    /* Update live PSRAM free % into Telemetry app model every 1 second. */
    if ((g_bg_ticks % 10u) == 0u) {
        size_t psram_total = heap_caps_get_total_size(MALLOC_CAP_SPIRAM);
        size_t psram_free = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
        if (psram_total > 0u) {
            int32_t pct = (int32_t)((psram_free * 100u) / psram_total);
            if (pct != rtos->model.ram_pct) {
                rtos->model.ram_pct = pct;
                (void)app_apply_dirty(&rtos->ui, &rtos->model, APP_DIRTY_RAM_PCT);
            }
        }
    }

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
    ESP_LOGI(TAG, "=== AutoOS Tab5 Firmware Boot (ESP32-P4NRW32 + kernel.at + tab5_suite.at) ===");

    /* 1. Initialize NVS for settings persistence. */
    esp_err_t nvs_err = nvs_flash_init();
    if (nvs_err == ESP_ERR_NVS_NO_FREE_PAGES || nvs_err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        nvs_err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(nvs_err);
    tab5_nvs_load_settings(&g_saved_settings);

    /* 2. Bring up M5Stack Tab5 hardware BSP. */
    tab5_hw_info_t hw = { 0 };
    esp_err_t bsp_err = tab5_bsp_init(&hw);
    ESP_LOGI(TAG, "BSP init=%s panel=%d touch=0x%02x ioe1=%d ioe2=%d ppa=%d display=%d",
             esp_err_to_name(bsp_err), (int)hw.panel_rev, (unsigned)hw.touch_addr,
             (int)hw.has_pi4ioe1, (int)hw.has_pi4ioe2, (int)hw.ppa_ready, (int)hw.display_ready);

    /* 3. Initialize LVGL v9.2.2 display (PPA 1280x720) & touch indev. */
    lv_init();
    (void)tab5_bsp_lvgl_display_create();
    (void)tab5_bsp_lvgl_touch_create();

    /* 4. Start Unified AutoOS RTOS (kernel.at) + AutoUI 6-App Suite (tab5_suite.at). */
    int32_t rc = autoos_rtos_ui_init(&g_rtos, 16, 100, tab5_bg_task1, NULL);
    if (rc != 0) {
        ESP_LOGE(TAG, "autoos_rtos_ui_init failed: %d", (int)rc);
    }

    /* Restore persisted theme & active app via kernel IPC! */
    if (g_saved_settings.dark_mode != g_rtos.model.dark_mode) {
        (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_TOGGLE_THEME, 0);
    }
    if (g_saved_settings.active_app != 0) {
        (void)autoos_rtos_ui_post(&g_rtos, APP_EVT_OPEN_APP, g_saved_settings.active_app);
    }
    (void)autoos_rtos_ui_step(&g_rtos, 16);

    /* Turn on backlight smoothly once first frame is rendered. */
    tab5_bsp_set_backlight(g_saved_settings.backlight_pct);
    ESP_LOGI(TAG, "AutoOS Tab5 UI live (backlight=%u%%)", (unsigned)g_saved_settings.backlight_pct);

    /* 5. Real-time monotonic tick loop driving AutoOS fn_tick/fn_advance + fn_dispatch(). */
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
