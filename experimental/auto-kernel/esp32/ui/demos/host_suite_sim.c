/* Headless 1280x720 automated end-to-end verification harness for core/tab5_suite.at.
 * Uses ONLY `app_model_defaults` + `app_init_self` (ZERO C business logic!),
 * drives real LVGL events & timers across all 6 embedded apps, asserts every state
 * transition, and captures 6 deterministic 1280x720 PPM frames. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_gen.h"

#define W 1280
#define H 720

static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];

static void check_fail(int line, const char *msg)
{
    fprintf(stderr, "TAB5-SUITE FAIL line=%d %s\n", line, msg);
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

static void pump(int steps, uint32_t dt_ms)
{
    for (int i = 0; i < steps; ++i) {
        lv_tick_inc(dt_ms);
        lv_timer_handler();
    }
}

static void send_evt(AppUi *ui, AppModel *m, int32_t evt, int32_t arg)
{
    uint32_t d = app_dispatch(m, evt, arg);
    if (d) {
        app_apply_dirty(ui, m, d);
    }
    pump(2, 20);
}

int main(int argc, char **argv)
{
    CHECK(argc == 2, "usage: host_suite_sim <out_dir>");
    const char *out_dir = argv[1];

    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    static AppModel model;
    static AppUi ui;
    app_model_defaults(&model);
    app_init_self(&ui, &model);
    pump(5, 20);

    /* 1. Launcher Home */
    save_ppm(out_dir, "suite_01_launcher.ppm");
    uint32_t h1 = fb_checksum();

    /* 2. Calculator: open App 1, press 7 (k=0), 4 (k=4), + (k=15), 2 (k=9), 6 (k=6), = (k=14) -> 100! */
    send_evt(&ui, &model, APP_EVT_OPEN_APP, 1);
    send_evt(&ui, &model, APP_EVT_CALC_KEY, 0);   /* 7 */
    send_evt(&ui, &model, APP_EVT_CALC_KEY, 4);   /* 4 -> 74 */
    send_evt(&ui, &model, APP_EVT_CALC_KEY, 15);  /* + */
    send_evt(&ui, &model, APP_EVT_CALC_KEY, 9);   /* 2 */
    send_evt(&ui, &model, APP_EVT_CALC_KEY, 6);   /* 6 -> 26 */
    send_evt(&ui, &model, APP_EVT_CALC_KEY, 14);  /* = -> 100 */
    CHECK(model.calc_val == 100, "calculator 74 + 26 == 100");
    save_ppm(out_dir, "suite_02_calculator.ppm");
    uint32_t h2 = fb_checksum();
    CHECK(h2 != h1, "calculator pixels differ from launcher");

    /* 3. Stopwatch: open App 2, Start, let REAL lv_timer tick 15x100ms, Lap! */
    send_evt(&ui, &model, APP_EVT_OPEN_APP, 2);
    send_evt(&ui, &model, APP_EVT_SW_TOGGLE, 0);
    pump(15, 100);
    CHECK(model.sw_tenths >= 10, "real lv_timer ticked stopwatch");
    send_evt(&ui, &model, APP_EVT_SW_LAP, 0);
    CHECK(model.sw_laps == 1 && model.sw_last_lap >= 10, "stopwatch lap captured");
    save_ppm(out_dir, "suite_03_stopwatch.ppm");
    uint32_t h3 = fb_checksum();
    CHECK(h3 != h2, "stopwatch pixels differ");

    /* 4. Weather: open App 3, pick Tokyo (city=1, 22C), toggle F -> 71F, switch Light theme! */
    send_evt(&ui, &model, APP_EVT_OPEN_APP, 3);
    send_evt(&ui, &model, APP_EVT_PICK_CITY, 1);
    send_evt(&ui, &model, APP_EVT_TOGGLE_UNIT, 0);
    send_evt(&ui, &model, APP_EVT_TOGGLE_THEME, 0);
    CHECK(model.city_idx == 1 && model.use_fahrenheit == true && model.dark_mode == false, "weather state ok");
    save_ppm(out_dir, "suite_04_weather_light.ppm");
    uint32_t h4 = fb_checksum();
    CHECK(h4 != h3, "weather light pixels differ");

    /* Switch back to Dark theme for Telemetry & Minesweeper */
    send_evt(&ui, &model, APP_EVT_TOGGLE_THEME, 0);

    /* 5. Live Streaming Telemetry Chart: open App 4, let timer stream 6 more samples! */
    send_evt(&ui, &model, APP_EVT_OPEN_APP, 4);
    int32_t seq_before = model.chart_seq;
    pump(12, 100);
    CHECK(model.chart_seq > seq_before, "real lv_timer streamed chart samples");
    save_ppm(out_dir, "suite_05_telemetry.ppm");
    uint32_t h5 = fb_checksum();
    CHECK(h5 != h4, "telemetry pixels differ");

    /* 6. Minesweeper 5x5: open App 5, reveal safe cells 0, 1, 5, 6, flag cell 2 (mine!) */
    send_evt(&ui, &model, APP_EVT_OPEN_APP, 5);
    send_evt(&ui, &model, APP_EVT_MINE_TAP, 0);
    send_evt(&ui, &model, APP_EVT_MINE_TAP, 1);
    send_evt(&ui, &model, APP_EVT_MINE_TAP, 5);
    send_evt(&ui, &model, APP_EVT_MINE_TAP, 6);
    send_evt(&ui, &model, APP_EVT_MINE_MODE_TOGGLE, 0);
    send_evt(&ui, &model, APP_EVT_MINE_TAP, 2);
    CHECK(model.mine_opened == 4 && model.mine_flags == 1 && model.mine_status == 0, "minesweeper reveal+flag ok");
    save_ppm(out_dir, "suite_06_minesweeper.ppm");
    uint32_t h6 = fb_checksum();
    CHECK(h6 != h5, "minesweeper pixels differ");

    /* Verify hitting a mine triggers loss state and Reset clears board */
    send_evt(&ui, &model, APP_EVT_MINE_MODE_TOGGLE, 0);
    send_evt(&ui, &model, APP_EVT_MINE_TAP, 10);
    CHECK(model.mine_status == 2, "minesweeper mine triggers loss");
    send_evt(&ui, &model, APP_EVT_MINE_RESET, 0);
    CHECK(model.mine_status == 0 && model.mine_opened == 0 && model.mine_flags == 0, "minesweeper reset ok");

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("TAB5_SUITE_PASS frames=%08x,%08x,%08x,%08x,%08x,%08x calc=%d sw=%d chart_seq=%d dirty=%u lv_mem=%zu/%zu frag=%u%%\n",
           h1, h2, h3, h4, h5, h6,
           (int)model.calc_val, (int)model.sw_tenths, (int)model.chart_seq,
           (unsigned)ui.dirty_applies,
           mon.total_size - mon.free_size, mon.total_size, (unsigned)mon.frag_pct);

    app_deinit(&ui);
    lv_deinit();
    return 0;
}
