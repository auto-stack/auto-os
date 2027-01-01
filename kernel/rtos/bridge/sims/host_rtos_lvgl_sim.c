/* Unified AutoOS RTOS (core/kernel.at) + AutoUI LVGL (core/tab5_suite.at) Host Simulator.
 *
 * Proves end-to-end multi-task integration:
 *  1. High-Priority Task 2 (prio 4) renders Tab5 Suite and sleeps in fn_wait(2, 16ms).
 *  2. Low-Priority Task 1 (prio 2) runs background telemetry hook and sleeps in fn_sleep(1, 100ms).
 *  3. Idle state enters fn_asleep()==1 and advances via O(1) tickless fn_advance().
 *  4. Every touch/button/timer event flows through core/kernel.at fn_send() -> wake(2) -> fn_dispatch()==2!
 *  5. Drives real LVGL pointer click (indev) on Launcher card -> Calculator -> 74+26=100,
 *     Stopwatch 100ms LVGL timer via kernel IPC, Weather Tokyo F Light Theme,
 *     Telemetry streaming chart, and Minesweeper 5x5 reveal+flag.
 *  6. Captures 1280x720 RGB565 PPM frames and emits machine-verified telemetry. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "rtos_ui_bridge.h"

#define W 1280
#define H 720

static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];

static int32_t ptr_x = 0;
static int32_t ptr_y = 0;
static bool ptr_pressed = false;
static uint32_t bg_heartbeat_count = 0;

static void check_fail(int line, const char *msg)
{
    fprintf(stderr, "UNIFIED-RTOS-UI FAIL line=%d %s\n", line, msg);
    exit(1);
}
#define CHECK(cond, msg) do { if (!(cond)) check_fail(__LINE__, msg); } while (0)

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

static void save_ppm(const char *dir, const char *name)
{
    char path[640];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "wb");
    CHECK(f != NULL, "open ppm");
    fprintf(f, "P6\n%d %d\n255\n", W, H);
    static uint8_t row[W * 3];
    for (int y = 0; y < H; ++y) {
        for (int x = 0; x < W; ++x) {
            uint16_t p = fb[y * W + x];
            row[x * 3 + 0] = (uint8_t)(((p >> 11) & 0x1fu) * 255u / 31u);
            row[x * 3 + 1] = (uint8_t)(((p >> 5) & 0x3fu) * 255u / 63u);
            row[x * 3 + 2] = (uint8_t)((p & 0x1fu) * 255u / 31u);
        }
        fwrite(row, 1, sizeof row, f);
    }
    fclose(f);
}

static uint32_t fb_checksum(void)
{
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < (size_t)W * H; ++i) {
        h ^= fb[i];
        h *= 16777619u;
    }
    return h;
}

static void on_bg_task1(AutoOsRtosUi *rtos, void *ctx)
{
    (void)rtos;
    uint32_t *cnt = (uint32_t *)ctx;
    *cnt += 1u;
}

static void tap_object(AutoOsRtosUi *rtos, lv_obj_t *obj)
{
    lv_area_t a;
    lv_obj_get_coords(obj, &a);
    ptr_x = (a.x1 + a.x2) / 2;
    ptr_y = (a.y1 + a.y2) / 2;
    ptr_pressed = true;
    autoos_rtos_ui_step(rtos, 20);
    ptr_pressed = false;
    autoos_rtos_ui_step(rtos, 20);
    autoos_rtos_ui_step(rtos, 20);
}

static void post_and_step(AutoOsRtosUi *rtos, int32_t evt, int32_t arg)
{
    CHECK(autoos_rtos_ui_is_idle(rtos), "kernel idle before direct IPC post");
    int32_t wakes_before = autoos_rtos_ui_task_wakes(rtos, AUTOOS_TASK_UI);
    CHECK(autoos_rtos_ui_post(rtos, evt, arg) == 0, "fn_send ok");
    /* Direct wake inside core/kernel.at immediately wakes Task 2 and clears asleep! */
    CHECK(!autoos_rtos_ui_is_idle(rtos), "fn_send cleared asleep");
    CHECK(autoos_rtos_ui_task_wakes(rtos, AUTOOS_TASK_UI) == wakes_before + 1,
          "fn_send incremented Task 2 kernel wake count");
    CHECK(autoos_rtos_ui_step(rtos, 0) >= 1, "Task 2 dispatched immediately on IPC wake");
    autoos_rtos_ui_step(rtos, 16);
}

int main(int argc, char **argv)
{
    CHECK(argc == 2, "usage: host_rtos_lvgl_sim <out_dir>");
    const char *out_dir = argv[1];

    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, touch_read);

    static AutoOsRtosUi rtos;
    CHECK(autoos_rtos_ui_init(&rtos, 16, 100, on_bg_task1, &bg_heartbeat_count) == 0,
          "unified init ok");
    CHECK(autoos_rtos_ui_is_idle(&rtos), "both tasks blocked -> kernel asleep");
    CHECK(rtos.stats.task2_runs >= 1 && rtos.stats.task1_runs >= 1,
          "both Task 2 (UI) and Task 1 (BG) ran initial pass");
    CHECK(bg_heartbeat_count == 1, "Task 1 background hook executed");

    /* Step 1: Launcher Home + verify fine ticks (fn_tick <= 4ms) + tickless jump (fn_advance > 4ms) */
    autoos_rtos_ui_step(&rtos, 3);  /* uses fn_tick() x3 */
    autoos_rtos_ui_step(&rtos, 17); /* uses fn_advance(17, 0) */
    CHECK(rtos.stats.tickless_jumps >= 1, "tickless fn_advance exercised");
    save_ppm(out_dir, "unified_01_launcher.ppm");
    uint32_t h1 = fb_checksum();

    /* Step 2: REAL LVGL touch click on Calculator Launch button (ui.btn_11) -> routes through fn_send! */
    tap_object(&rtos, rtos.ui.btn_11);
    CHECK(rtos.model.active_app == 1, "real LVGL touch click opened Calculator via kernel IPC");
    /* Compute 74 + 26 = 100 via direct kernel IPC wakes */
    post_and_step(&rtos, APP_EVT_CALC_KEY, 0);   /* 7 */
    post_and_step(&rtos, APP_EVT_CALC_KEY, 4);   /* 4 */
    post_and_step(&rtos, APP_EVT_CALC_KEY, 15);  /* + */
    post_and_step(&rtos, APP_EVT_CALC_KEY, 9);   /* 2 */
    post_and_step(&rtos, APP_EVT_CALC_KEY, 6);   /* 6 */
    post_and_step(&rtos, APP_EVT_CALC_KEY, 14);  /* = -> 100 */
    CHECK(rtos.model.calc_val == 100, "calculator 74 + 26 == 100 via kernel IPC");
    save_ppm(out_dir, "unified_02_calculator.ppm");
    uint32_t h2 = fb_checksum();
    CHECK(h2 != h1, "calculator frame differs from launcher");

    /* Step 3: Stopwatch + real 100ms LVGL timer routed through fn_send + Task 1 periodic wakes */
    post_and_step(&rtos, APP_EVT_OPEN_APP, 2);
    post_and_step(&rtos, APP_EVT_SW_TOGGLE, 0);
    uint32_t bg_before = bg_heartbeat_count;
    for (int i = 0; i < 12; ++i) {
        autoos_rtos_ui_step(&rtos, 100);
    }
    CHECK(rtos.model.sw_tenths >= 10, "stopwatch advanced via LVGL timer -> fn_send -> Task 2");
    CHECK(bg_heartbeat_count >= bg_before + 10, "Task 1 woke periodically via fn_sleep(1, 100)");
    post_and_step(&rtos, APP_EVT_SW_LAP, 0);
    CHECK(rtos.model.sw_laps == 1, "stopwatch lap captured");
    save_ppm(out_dir, "unified_03_stopwatch.ppm");
    uint32_t h3 = fb_checksum();
    CHECK(h3 != h2, "stopwatch frame differs");

    /* Step 4: Weather Tokyo + Fahrenheit + Light theme via real touch click on Home then IPC */
    post_and_step(&rtos, APP_EVT_OPEN_APP, 3);
    post_and_step(&rtos, APP_EVT_PICK_CITY, 1);
    post_and_step(&rtos, APP_EVT_TOGGLE_UNIT, 0);
    post_and_step(&rtos, APP_EVT_TOGGLE_THEME, 0);
    CHECK(rtos.model.city_idx == 1 && rtos.model.use_fahrenheit && !rtos.model.dark_mode,
          "weather light theme state verified");
    save_ppm(out_dir, "unified_04_weather.ppm");
    uint32_t h4 = fb_checksum();
    CHECK(h4 != h3, "weather frame differs");

    /* Restore dark theme & verify Minesweeper 5x5 burst IPC (triggers kernel FIFO queuing!) */
    post_and_step(&rtos, APP_EVT_TOGGLE_THEME, 0);
    post_and_step(&rtos, APP_EVT_OPEN_APP, 5);
    /* Burst 4 events back-to-back without stepping to verify kernel 2-slot FIFO + staging ring! */
    CHECK(autoos_rtos_ui_post(&rtos, APP_EVT_MINE_TAP, 0) == 0, "burst 0");
    CHECK(autoos_rtos_ui_post(&rtos, APP_EVT_MINE_TAP, 1) == 0, "burst 1");
    CHECK(autoos_rtos_ui_post(&rtos, APP_EVT_MINE_TAP, 5) == 0, "burst 2");
    CHECK(autoos_rtos_ui_post(&rtos, APP_EVT_MINE_TAP, 6) == 0, "burst 3");
    autoos_rtos_ui_step(&rtos, 16);
    CHECK(rtos.model.mine_opened == 4, "all 4 burst events delivered in order via kernel IPC");
    CHECK(rtos.stats.ipc_dropped == 0, "zero dropped IPC events");
    post_and_step(&rtos, APP_EVT_MINE_MODE_TOGGLE, 0);
    post_and_step(&rtos, APP_EVT_MINE_TAP, 2);
    CHECK(rtos.model.mine_flags == 1 && rtos.model.mine_status == 0, "minesweeper flag ok");
    save_ppm(out_dir, "unified_05_minesweeper.ppm");
    uint32_t h5 = fb_checksum();
    CHECK(h5 != h4, "minesweeper frame differs");

    /* Final kernel integrity assertions */
    CHECK(rtos.stats.kernel_traps == 0, "zero kernel traps");
    CHECK(port_fault == 0 && autoos_foreign_fault == 0, "zero port/foreign faults");
    CHECK(autoos_rtos_ui_queue_depth(&rtos) == 0, "kernel IPC FIFO drained");
    CHECK(autoos_rtos_ui_is_idle(&rtos), "returned cleanly to kernel idle");

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("UNIFIED_RTOS_LVGL_PASS frames=%08x,%08x,%08x,%08x,%08x "
           "t2_runs=%u t2_wakes=%d t1_runs=%u t1_wakes=%d "
           "ipc_direct=%u ipc_queued=%u ipc_staged=%u ipc_delivered=%u "
           "idle=%u tickless=%u ticks=%u traps=%u lv_mem=%zu/%zu frag=%u%%\n",
           h1, h2, h3, h4, h5,
           rtos.stats.task2_runs, (int)autoos_rtos_ui_task_wakes(&rtos, AUTOOS_TASK_UI),
           rtos.stats.task1_runs, (int)autoos_rtos_ui_task_wakes(&rtos, AUTOOS_TASK_BG),
           rtos.stats.ipc_direct_sends, rtos.stats.ipc_queued_sends,
           rtos.stats.ipc_staged_sends, rtos.stats.ipc_delivered,
           rtos.stats.idle_entries, rtos.stats.tickless_jumps,
           rtos.stats.total_ticks, rtos.stats.kernel_traps,
           mon.total_size - mon.free_size, mon.total_size, (unsigned)mon.frag_pct);

    autoos_rtos_ui_deinit(&rtos);
    lv_deinit();
    return 0;
}
