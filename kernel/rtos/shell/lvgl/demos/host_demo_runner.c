/* Universal LVGL v9.2.2 host runner for unmodified a2lvgl-compiled AutoUI apps
 * (`widget App` -> app_gen.{h,c}). Zero app-specific C event glue: uses `app_init_self`.
 *
 * Build modes:
 *   Default (headless): renders 1280x720 RGB565 frames, exercises real LVGL events/
 *                       theme switching/input sync, writes PPM snapshots, prints metrics.
 *   -DAUTO_LVGL_X11=1 : opens a live interactive X11 desktop window with mouse + keyboard!
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef AUTO_LVGL_X11
#include <time.h>
#include <unistd.h>
#include "src/drivers/x11/lv_x11.h"
#endif

#include "app_gen.h"

#define W 1280
#define H 720

#ifndef AUTO_LVGL_X11
static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];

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

static void save_ppm(const char *path)
{
    FILE *f = fopen(path, "wb");
    if (!f) {
        fprintf(stderr, "DEMO_RUNNER FAIL open %s\n", path);
        exit(1);
    }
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

/* Recursively find Nth clickable button or textarea in the active screen for generic testing. */
static lv_obj_t *find_nth_class(lv_obj_t *root, const lv_obj_class_t *cls, int *idx)
{
    if (!root) {
        return NULL;
    }
    if (lv_obj_check_type(root, cls)) {
        if (*idx == 0) {
            return root;
        }
        --(*idx);
    }
    uint32_t cnt = lv_obj_get_child_count(root);
    for (uint32_t i = 0; i < cnt; ++i) {
        lv_obj_t *hit = find_nth_class(lv_obj_get_child(root, (int32_t)i), cls, idx);
        if (hit) {
            return hit;
        }
    }
    return NULL;
}

static void fire_click(lv_obj_t *obj)
{
    if (!obj) {
        return;
    }
    lv_obj_send_event(obj, LV_EVENT_CLICKED, NULL);
    pump(3, 20);
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: host_demo_sim <demo_name> <out_dir>\n");
        return 2;
    }
    const char *demo = argv[1];
    const char *out_dir = argv[2];

    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    static AppModel model;
    static AppUi ui;
    app_model_defaults(&model);
    app_init_self(&ui, &model);
    pump(4, 20);

    char path[640];
    snprintf(path, sizeof path, "%s/%s_01_init.ppm", out_dir, demo);
    save_ppm(path);
    uint32_t h1 = fb_checksum();
    uint32_t h2 = h1;

    /* Interactive smoke per demo (zero app-specific model field coupling; drives real LVGL widgets!). */
    lv_obj_t *scr = lv_screen_active();
    if (strcmp(demo, "002-counter") == 0) {
        /* Click button[2] ("+") twice, then button[4] ("Solarized"), then button[5] ("Dark"). */
        int k = 2;
        lv_obj_t *btn_plus = find_nth_class(scr, &lv_button_class, &k);
        fire_click(btn_plus);
        fire_click(btn_plus);
        k = 4;
        fire_click(find_nth_class(scr, &lv_button_class, &k));
        k = 5;
        fire_click(find_nth_class(scr, &lv_button_class, &k));
        snprintf(path, sizeof path, "%s/%s_02_interacted.ppm", out_dir, demo);
        save_ppm(path);
        h2 = fb_checksum();
        if (h2 == h1) {
            fprintf(stderr, "DEMO_RUNNER FAIL %s pixels unchanged after click\n", demo);
            return 1;
        }
    } else if (strcmp(demo, "003-converter") == 0) {
        /* Type "100" into Celsius input -> Fahrenheit auto-updates to "212"! */
        int k = 0;
        lv_obj_t *ta_c = find_nth_class(scr, &lv_textarea_class, &k);
        if (ta_c) {
            lv_textarea_set_text(ta_c, "100");
            lv_obj_send_event(ta_c, LV_EVENT_VALUE_CHANGED, NULL);
            pump(4, 20);
        }
        k = 1;
        lv_obj_t *ta_f = find_nth_class(scr, &lv_textarea_class, &k);
        const char *f_txt = ta_f ? lv_textarea_get_text(ta_f) : "";
        if (strcmp(f_txt, "212") != 0) {
            fprintf(stderr, "DEMO_RUNNER FAIL 003-converter expected F='212', got '%s'\n", f_txt);
            return 1;
        }
        snprintf(path, sizeof path, "%s/%s_02_interacted.ppm", out_dir, demo);
        save_ppm(path);
        h2 = fb_checksum();
    } else if (strcmp(demo, "005-login") == 0) {
        /* Click Submit (button[3]) with empty email/password -> validation errors appear + toggle dark! */
        int k = 3;
        fire_click(find_nth_class(scr, &lv_button_class, &k));
        k = 2;
        fire_click(find_nth_class(scr, &lv_button_class, &k));
        snprintf(path, sizeof path, "%s/%s_02_interacted.ppm", out_dir, demo);
        save_ppm(path);
        h2 = fb_checksum();
        if (h2 == h1) {
            fprintf(stderr, "DEMO_RUNNER FAIL %s pixels unchanged after validation+theme\n", demo);
            return 1;
        }
    }

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("DEMO_PASS name=%s frames=%08x,%08x dirty=%u lv_mem=%zu/%zu frag=%u%%\n",
           demo, h1, h2, (unsigned)ui.dirty_applies,
           mon.total_size - mon.free_size, mon.total_size, (unsigned)mon.frag_pct);

    app_deinit(&ui);
    lv_deinit();
    return 0;
}
#else
static uint32_t now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000u + ts.tv_nsec / 1000000u);
}

int main(int argc, char **argv)
{
    const char *title = (argc >= 2) ? argv[1] : "AutoUI LVGL Preview";
    lv_init();
    lv_tick_set_cb(now_ms);
    lv_display_t *disp = lv_x11_window_create(title, W, H);
    if (!disp) {
        fprintf(stderr, "Failed to create X11 window (is DISPLAY set?)\n");
        return 1;
    }
    lv_x11_inputs_create(disp, NULL);

    static AppModel model;
    static AppUi ui;
    app_model_defaults(&model);
    app_init_self(&ui, &model);

    while (1) {
        uint32_t delay = lv_timer_handler();
        if (delay > 16u) {
            delay = 16u;
        }
        usleep(delay * 1000u);
    }
    app_deinit(&ui);
    lv_deinit();
    return 0;
}
#endif
