/* Headless Linux/Windows LVGL v9.2.2 simulation harness for AutoOS Tab5 (1280x720 RGB565).
 * Drives the same a2c-generated app_shell.at + tab5_ui.c with an explicit virtual clock,
 * real LVGL pointer hit-testing, backing NVRAM file, 100 Light-sleep cycles, and power-cycle
 * cold-restart verification. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_port.h"
#include "tab5_ui.h"

static uint16_t fb[TAB5_WIDTH * TAB5_HEIGHT];
static uint16_t draw_buf[TAB5_WIDTH * 40];
static uint32_t flush_count;
static char nvram_path[512];
static char out_dir[512];

static int32_t ptr_x, ptr_y;
static lv_indev_state_t ptr_state = LV_INDEV_STATE_RELEASED;

static void check_fail(int line, const char *msg)
{
    fprintf(stderr, "OS126-UI FAIL line=%d %s\n", line, msg);
    exit(1);
}
#define CHECK(cond, msg) do { if (!(cond)) check_fail(__LINE__, msg); } while (0)

static int32_t ok(a2x_result r)
{
    CHECK(!r.trap && !app_port_fault, "Auto trap or port fault");
    return r.value;
}

static void disp_flush(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    const uint16_t *src = (const uint16_t *)px_map;
    for (int32_t y = area->y1; y <= area->y2; ++y) {
        uint16_t *dst = &fb[y * TAB5_WIDTH + area->x1];
        int32_t w = area->x2 - area->x1 + 1;
        memcpy(dst, src, (size_t)w * sizeof(uint16_t));
        src += w;
    }
    ++flush_count;
    lv_display_flush_ready(disp);
}

static void indev_read(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    data->point.x = ptr_x;
    data->point.y = ptr_y;
    data->state = ptr_state;
}

static int host_nv_commit(const int32_t rec[APP_NV_WORDS])
{
    FILE *f = fopen(nvram_path, "wb");
    if (!f) return -1;
    size_t n = fwrite(rec, sizeof(int32_t), APP_NV_WORDS, f);
    fclose(f);
    return n == APP_NV_WORDS ? 0 : -1;
}

static void host_nv_load_file(void)
{
    int32_t rec[APP_NV_WORDS] = {0, 0, 0, 0};
    FILE *f = fopen(nvram_path, "rb");
    if (f) {
        (void)fread(rec, sizeof(int32_t), APP_NV_WORDS, f);
        fclose(f);
    }
    app_port_set_nvram(rec);
}

static void save_ppm(const char *name)
{
    char path[640];
    snprintf(path, sizeof path, "%s/%s", out_dir, name);
    FILE *f = fopen(path, "wb");
    CHECK(f != NULL, "open ppm");
    fprintf(f, "P6\n%d %d\n255\n", TAB5_WIDTH, TAB5_HEIGHT);
    static uint8_t row[TAB5_WIDTH * 3];
    for (int y = 0; y < TAB5_HEIGHT; ++y) {
        for (int x = 0; x < TAB5_WIDTH; ++x) {
            uint16_t p = fb[y * TAB5_WIDTH + x];
            uint8_t r = (uint8_t)(((p >> 11) & 0x1fu) * 255u / 31u);
            uint8_t g = (uint8_t)(((p >> 5) & 0x3fu) * 255u / 63u);
            uint8_t b = (uint8_t)((p & 0x1fu) * 255u / 31u);
            row[x * 3 + 0] = r;
            row[x * 3 + 1] = g;
            row[x * 3 + 2] = b;
        }
        fwrite(row, 1, sizeof row, f);
    }
    fclose(f);
}

static uint32_t fb_checksum(void)
{
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < TAB5_WIDTH * TAB5_HEIGHT; ++i) {
        h ^= fb[i];
        h *= 16777619u;
    }
    return h;
}

static uint32_t fb_nonzero_pixels(void)
{
    uint32_t n = 0;
    for (size_t i = 0; i < TAB5_WIDTH * TAB5_HEIGHT; ++i) {
        if (fb[i] != 0) ++n;
    }
    return n;
}

static void render_frame(Tab5Ui *ui)
{
    (void)tab5_ui_pump(ui);
    lv_tick_inc(20);
    lv_timer_handler();
}

static void touch_click_widget(Tab5Ui *ui, lv_obj_t *btn)
{
    int32_t x = 0, y = 0;
    tab5_ui_widget_center(btn, &x, &y);
    ptr_x = x;
    ptr_y = y;
    ptr_state = LV_INDEV_STATE_PRESSED;
    for (int i = 0; i < 3; ++i) {
        lv_tick_inc(20);
        lv_timer_handler();
    }
    ptr_state = LV_INDEV_STATE_RELEASED;
    for (int i = 0; i < 3; ++i) {
        lv_tick_inc(20);
        lv_timer_handler();
    }
    render_frame(ui);
}

static void boot_session(Tab5Ui *ui, int32_t start_tick, lv_display_t **out_disp)
{
    memset(fb, 0, sizeof fb);
    flush_count = 0;
    app_port_reset_ram();
    app_port_set_commit_hook(host_nv_commit);
    host_nv_load_file();

    lv_init();
    lv_display_t *disp = lv_display_create(TAB5_WIDTH, TAB5_HEIGHT);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, indev_read);
    lv_indev_set_display(indev, disp);

    (void)ok(fn_app_init(start_tick));
    CHECK(tab5_ui_init(ui) == 0, "tab5_ui_init");
    render_frame(ui);
    *out_disp = disp;
}

int main(int argc, char **argv)
{
    CHECK(argc == 2, "usage: host_lvgl_sim <out_dir>");
    snprintf(out_dir, sizeof out_dir, "%s", argv[1]);
    snprintf(nvram_path, sizeof nvram_path, "%s/nvram.bin", out_dir);
    remove(nvram_path);

    Tab5Ui ui;
    lv_display_t *disp = NULL;

    /* 1. Cold boot with empty NVRAM -> fallback to defaults (brightness=70, theme=Light). */
    boot_session(&ui, 65500, &disp);
    CHECK(ok(fn_app_screen()) == 0, "splash screen");
    CHECK(ok(fn_app_brightness()) == 70 && ok(fn_app_theme()) == 0, "default settings");
    CHECK(ok(fn_app_settings_status()) == 1, "fallback status");
    CHECK(ui.current_backlight == 70, "initial backlight");
    CHECK(flush_count > 0 && fb_nonzero_pixels() > 100000, "splash rendered");
    save_ppm("frame_01_splash.ppm");
    uint32_t h1 = fb_checksum();

    /* 2. Real LVGL touch click on Enter button -> Control screen. */
    touch_click_widget(&ui, ui.gen.btn_enter);
    CHECK(ok(fn_app_screen()) == 1, "control screen after Enter click");
    save_ppm("frame_02_control_light.ppm");
    uint32_t h2 = fb_checksum();
    uint16_t light_corner = fb[8 * TAB5_WIDTH + 8];
    CHECK(h2 != h1 && light_corner > 0x8000u, "light screen rendered");

    /* 3. Real LVGL touch clicks: Brightness + twice (70->90), Theme -> Dark, Save. */
    touch_click_widget(&ui, ui.gen.btn_inc);
    touch_click_widget(&ui, ui.gen.btn_inc);
    touch_click_widget(&ui, ui.gen.btn_theme);
    touch_click_widget(&ui, ui.gen.btn_save);
    CHECK(ok(fn_app_brightness()) == 90 && ui.current_backlight == 90, "brightness 90");
    CHECK(ok(fn_app_theme()) == 1, "dark theme");
    CHECK(ok(fn_app_settings_status()) == 3 && app_nv_commits == 1, "settings saved");
    save_ppm("frame_03_control_dark_90.ppm");
    uint32_t h3 = fb_checksum();
    uint16_t dark_corner = fb[8 * TAB5_WIDTH + 8];
    CHECK(h3 != h2 && dark_corner < 0x3000u, "dark theme pixels changed");

    /* 4. Light-sleep & RTC timer wakeup: 100 cycles including 16-bit tick wraparound! */
    for (int cycle = 0; cycle < 100; ++cycle) {
        if (cycle == 0) {
            touch_click_widget(&ui, ui.gen.btn_sleep);
        } else {
            CHECK(ok(fn_app_enqueue(EVT_SLEEP_NOW, 50)) == 0, "enqueue sleep");
            render_frame(&ui);
        }
        CHECK(ok(fn_app_screen()) == 2 && ui.current_backlight == 0, "in light-sleep");
        CHECK(ok(fn_app_next_deadline()) == 50, "sleep deadline 50");
        if (cycle == 0) {
            CHECK(fb_nonzero_pixels() == 0, "sleep screen blank");
            /* First cycle: step tick-by-tick across 65500 -> 65550 (and verify wrap!). */
            for (int t = 0; t < 49; ++t) {
                (void)ok(fn_app_tick());
                CHECK(ok(fn_app_screen()) == 2, "still sleeping before deadline");
            }
            (void)ok(fn_app_tick());
            render_frame(&ui);
        } else {
            /* Remaining cycles: simulate Tickless RTC wake interrupt via EVT_RTC_WAKE. */
            CHECK(ok(fn_app_enqueue(EVT_RTC_WAKE, 0)) == 0, "enqueue RTC wake");
            render_frame(&ui);
        }
        CHECK(ok(fn_app_screen()) == 1 && ui.current_backlight == 90, "restored after wake");
        CHECK(ok(fn_app_brightness()) == 90 && ok(fn_app_theme()) == 1, "state intact after wake");
        CHECK(ok(fn_app_wake_count()) == cycle + 1, "wake count monotonic");
    }
    save_ppm("frame_04_after_100_wakes.ppm");
    uint32_t h4 = fb_checksum();
    CHECK(h4 != h3, "wake count badge updated");

    /* 5. Bounded 8-slot FIFO full & drop negative check. */
    for (int i = 0; i < 8; ++i) CHECK(ok(fn_app_enqueue(EVT_BRIGHT_INC, 0)) == 0, "fill fifo");
    CHECK(ok(fn_app_enqueue(EVT_BRIGHT_INC, 0)) == -1, "9th enqueue rejected full");
    CHECK(ok(fn_app_queue_depth()) == 8 && ok(fn_app_queue_drops()) == 1, "fifo full stats");
    render_frame(&ui);
    CHECK(ok(fn_app_brightness()) == 100 && ok(fn_app_queue_depth()) == 0, "clamped at 100");
    uint32_t session1_dirty = ui.gen.dirty_applies;
    lv_deinit();

    /* 6. Cold power-cycle restart: settings must restore from nvram.bin (brightness=90, Dark). */
    boot_session(&ui, 10, &disp);
    CHECK(ok(fn_app_screen()) == 0, "reboot starts on splash");
    CHECK(ok(fn_app_brightness()) == 90 && ok(fn_app_theme()) == 1, "restored settings");
    CHECK(ok(fn_app_settings_status()) == 2, "restored status");
    touch_click_widget(&ui, ui.gen.btn_enter);
    CHECK(ok(fn_app_screen()) == 1, "entered control after reboot");
    lv_deinit();

    /* 7. Corrupt 1 bit in nvram.bin -> cold restart must reject checksum and fall back to defaults. */
    int32_t rec[APP_NV_WORDS];
    FILE *f = fopen(nvram_path, "rb");
    CHECK(f && fread(rec, sizeof(int32_t), APP_NV_WORDS, f) == APP_NV_WORDS, "read nvram");
    fclose(f);
    rec[1] ^= 1; /* corrupt brightness word */
    CHECK(host_nv_commit(rec) == 0, "write corrupt nvram");

    boot_session(&ui, 20, &disp);
    CHECK(ok(fn_app_brightness()) == 70 && ok(fn_app_theme()) == 0, "corrupt fallback defaults");
    CHECK(ok(fn_app_settings_status()) == 1, "corrupt fallback status");
    lv_deinit();

    printf("OS126-UI PASS frames=%08x,%08x,%08x,%08x wakes=100 commits=%u dirty=%u\n",
           h1, h2, h3, h4, (unsigned)app_nv_commits, (unsigned)session1_dirty);
    return 0;
}
