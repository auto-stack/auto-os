/* 10,000-Event Soak & Zero-Leak Stress Benchmark for AutoOS v2 Microkernel +
 * Modular Chinese Tab5 OS Shell (Noto Sans CJK SC + Virtual Keyboard + Animations).
 *
 * Enforces strict production gates:
 *  - 10,000 mixed interactive UI / timer / theme / keyboard / PIP contention events
 *  - Steady-state lv_mem net growth <= 64 B between step 1,000 and step 10,000 (zero leak!)
 *  - LVGL memory fragmentation <= 2%
 *  - Zero kernel traps, zero port faults, zero dropped IPC events */
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "rtos_ui_bridge_v2.h"

#define W 1280
#define H 720
#define STRESS_ITERS 10000

static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];
static uint32_t g_nvs_writes = 0;
static uint32_t g_sensor_ticks = 0;

static void fail(int line, const char *msg)
{
    fprintf(stderr, "STRESS-V2 FAIL line=%d %s\n", line, msg);
    exit(1);
}
#define CHECK(c, m) do { if (!(c)) fail(__LINE__, m); } while (0)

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

static void on_actuator(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    static int32_t last_bl = -1;
    if (rtos->model.brightness != last_bl) {
        last_bl = rtos->model.brightness;
        (void)autoos_v2_ui_request_nvs(rtos);
    }
}

static void on_sensor(AutoOsV2Ui *rtos, void *ctx)
{
    (void)ctx;
    g_sensor_ticks += 1u;
    rtos->model.imu_pitch = (int32_t)((g_sensor_ticks % 15u) - 7);
    rtos->model.batt_pct = 80 + (int32_t)(g_sensor_ticks % 20u);
    (void)app_apply_dirty(&rtos->ui, &rtos->model, APP_DIRTY_IMU_PITCH | APP_DIRTY_BATT_PCT);
}

static void on_nvs(AutoOsV2Ui *rtos, void *ctx)
{
    (void)rtos;
    (void)ctx;
    g_nvs_writes += 1u;
}

static uint64_t mono_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

int main(void)
{
    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    AutoOsV2Hooks hooks = {
        .actuator_hook = on_actuator,
        .sensor_hook = on_sensor,
        .nvs_hook = on_nvs,
        .heartbeat_hook = NULL,
        .ctx = NULL,
    };
    static AutoOsV2Ui rtos;
    CHECK(autoos_v2_ui_init(&rtos, 16, 1000, &hooks) == 0, "v2 init ok");

    size_t mem_at_1k = 0;
    uint64_t t0 = mono_ns();

    for (int i = 1; i <= STRESS_ITERS; ++i) {
        switch (i % 10) {
            case 0:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_OPEN_APP, (i / 10) % 9) == 0, "open app");
                break;
            case 1:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_TOGGLE_CTRL, 0) == 0, "toggle ctrl");
                break;
            case 2:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_SET_BRIGHTNESS, 20 + (i % 80)) == 0, "bright");
                break;
            case 3:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_SET_VOLUME, i % 101) == 0, "vol");
                break;
            case 4:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_TOGGLE_THEME, 0) == 0, "theme");
                break;
            case 5:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_CYCLE_PALETTE, 0) == 0, "palette");
                break;
            case 6:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_CALC_KEY, i % 16) == 0, "calc");
                break;
            case 7:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_MINE_TAP, i % 25) == 0, "mine");
                if ((i % 250) == 7) {
                    CHECK(autoos_v2_ui_post(&rtos, APP_EVT_MINE_RESET, 0) == 0, "mine reset");
                }
                break;
            case 8:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_PICK_CITY, i % 4) == 0, "city");
                break;
            case 9:
                CHECK(autoos_v2_ui_post(&rtos, APP_EVT_NOTE_PRESET, (i % 2) + 1) == 0, "note");
                break;
        }

        /* Periodically exercise real PIP priority boost on MTX_MODEL every 500 events */
        if ((i % 500) == 0) {
            CHECK(fn_k2_q_send(K2_Q_SENSOR, 1, 0).value == 0, "pip wake sen");
            CHECK(fn_k2_mtx_lock(K2_TASK_SENSOR, K2_MTX_MODEL, 0).value == 0, "pip lock sen");
            CHECK(fn_k2_q_send(K2_Q_UI_EVENTS, k2_ipc_pack(APP_EVT_GO_HOME, 0), 0).value == 0, "pip wake ui");
            CHECK(fn_k2_mtx_lock(K2_TASK_UI, K2_MTX_MODEL, 50).value == -2, "pip block ui");
            CHECK(fn_k2_task_prio(K2_TASK_SENSOR).value == K2_PRIO_UI, "pip boosted");
            CHECK(fn_k2_mtx_unlock(K2_TASK_SENSOR, K2_MTX_MODEL).value == 0, "pip unlock sen");
            CHECK(fn_k2_mtx_unlock(K2_TASK_UI, K2_MTX_MODEL).value == 0, "pip unlock ui");
        }

        autoos_v2_ui_step(&rtos, 16);

        if (i == 1000) {
            lv_mem_monitor_t m1;
            lv_mem_monitor(&m1);
            mem_at_1k = m1.total_size - m1.free_size;
        }
    }

    /* Let any active 180ms lv_anim_t finish cleanly before final memory audit */
    for (int k = 0; k < 15; ++k) {
        autoos_v2_ui_step(&rtos, 20);
    }

    uint64_t elapsed_ns = mono_ns() - t0;
    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    size_t mem_final = mon.total_size - mon.free_size;
    long delta_bytes = (long)mem_final - (long)mem_at_1k;

    CHECK(rtos.stats.kernel_traps == 0 && port_fault == 0 && autoos_v2_foreign_fault == 0,
          "zero kernel/port traps");
    CHECK(rtos.stats.ipc_dropped == 0, "zero dropped IPC events");
    CHECK(delta_bytes <= 64, "zero steady-state lv_mem leak over 9,000 events");
    CHECK(mon.frag_pct <= 2u, "lv_mem fragmentation <= 2%");
    CHECK(autoos_v2_ui_pi_boosts(&rtos) >= 20, "PIP exercised >= 20 times");

    double us_per_evt = ((double)elapsed_ns / 1000.0) / (double)STRESS_ITERS;
    printf("STRESS_V2_PASS iters=%d elapsed_ms=%.1f us_per_evt=%.2f "
           "switches=%d pi_boosts=%d tmr_fires=%d nvs=%u sensors=%u "
           "lv_mem_1k=%zu lv_mem_10k=%zu delta=%+ldB frag=%u%%\n",
           STRESS_ITERS, (double)elapsed_ns / 1e6, us_per_evt,
           (int)autoos_v2_ui_switches(&rtos), (int)autoos_v2_ui_pi_boosts(&rtos),
           (int)autoos_v2_ui_timer_fires(&rtos), g_nvs_writes, g_sensor_ticks,
           mem_at_1k, mem_final, delta_bytes, (unsigned)mon.frag_pct);

    autoos_v2_ui_deinit(&rtos);
    lv_deinit();
    return 0;
}
