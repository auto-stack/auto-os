/* Headless 1280x720 RGB565 LVGL v9.2.2 simulator for AutoOS Widgets Gallery
 * (compiled from core/widgets_gallery.at via a2lvgl). Exercises all 20 Category 2
 * widget families, real LVGL pointer hit-testing, dirty-bitmask updates, and exports
 * 4 deterministic 1280x720 PPM frames. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "widgets_gallery_gen.h"

#define W 1280
#define H 720

static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];
static char out_dir[512];
static int32_t ptr_x, ptr_y;
static lv_indev_state_t ptr_state = LV_INDEV_STATE_RELEASED;

typedef struct {
    WidgetsGalleryModel model;
    uint32_t pending_dirty;
    uint32_t event_count;
    int32_t last_event;
    int32_t last_arg;
} GalleryApp;

static void check_fail(int line, const char *msg)
{
    fprintf(stderr, "OS126-GALLERY FAIL line=%d %s\n", line, msg);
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

static void indev_read(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    data->point.x = ptr_x;
    data->point.y = ptr_y;
    data->state = ptr_state;
}

static void on_gallery_event(int32_t evt, int32_t arg, void *ctx)
{
    GalleryApp *app = (GalleryApp *)ctx;
    ++app->event_count;
    app->last_event = evt;
    app->last_arg = arg;
    switch (evt) {
    case WIDGETS_GALLERY_EVT_SWITCH_TAB:
        app->model.active_tab = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_ACTIVE_TAB;
        break;
    case WIDGETS_GALLERY_EVT_TOGGLE_AUTO_SLEEP:
        app->model.auto_sleep = arg != 0;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_AUTO_SLEEP;
        break;
    case WIDGETS_GALLERY_EVT_TOGGLE_WIFI:
        app->model.wifi_on = arg != 0;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_WIFI_ON;
        break;
    case WIDGETS_GALLERY_EVT_SET_BRIGHTNESS:
        app->model.brightness = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_BRIGHTNESS;
        break;
    case WIDGETS_GALLERY_EVT_PICK_PROFILE:
        app->model.profile = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_PROFILE;
        break;
    case WIDGETS_GALLERY_EVT_PICK_WAKE_HOUR:
        app->model.wake_hour = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_WAKE_HOUR;
        break;
    case WIDGETS_GALLERY_EVT_PICK_MODE:
        app->model.mode = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_MODE;
        break;
    case WIDGETS_GALLERY_EVT_PICK_UNIT:
        app->model.unit = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_UNIT;
        break;
    case WIDGETS_GALLERY_EVT_SET_TARGET_TEMP:
        app->model.target_temp = arg;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_TARGET_TEMP;
        break;
    case WIDGETS_GALLERY_EVT_TOGGLE_SECTION:
        app->model.sec_open = !app->model.sec_open;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_SEC_OPEN;
        break;
    case WIDGETS_GALLERY_EVT_OPEN_DIALOG:
        app->model.dialog_open = true;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_DIALOG_OPEN;
        break;
    case WIDGETS_GALLERY_EVT_CLOSE_DIALOG:
        app->model.dialog_open = false;
        app->pending_dirty |= WIDGETS_GALLERY_DIRTY_DIALOG_OPEN;
        break;
    default:
        break;
    }
}

static void pump(WidgetsGalleryUi *ui, GalleryApp *app)
{
    if (app->pending_dirty) {
        uint32_t m = app->pending_dirty;
        app->pending_dirty = 0;
        widgets_gallery_apply_dirty(ui, &app->model, m);
    }
    lv_tick_inc(20);
    lv_timer_handler();
}

static void click_widget(WidgetsGalleryUi *ui, GalleryApp *app, lv_obj_t *obj)
{
    lv_obj_update_layout(lv_screen_active());
    lv_area_t area;
    lv_obj_get_coords(obj, &area);
    ptr_x = (area.x1 + area.x2) / 2;
    ptr_y = (area.y1 + area.y2) / 2;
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
    pump(ui, app);
}

static void save_ppm(const char *name)
{
    char path[640];
    snprintf(path, sizeof path, "%s/%s", out_dir, name);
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

int main(int argc, char **argv)
{
    CHECK(argc == 2, "usage: host_gallery_sim <out_dir>");
    snprintf(out_dir, sizeof out_dir, "%s", argv[1]);

    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, indev_read);
    lv_indev_set_display(indev, disp);

    GalleryApp app;
    memset(&app, 0, sizeof app);
    widgets_gallery_model_defaults(&app.model);
    app.pending_dirty = WIDGETS_GALLERY_DIRTY_ALL;

    WidgetsGalleryUi ui;
    widgets_gallery_init(&ui, on_gallery_event, &app);
    pump(&ui, &app);

    /* 1. Interact on Tab 1 (Controls): click checkbox, radio Turbo, toggle F, update brightness & temp */
    click_widget(&ui, &app, ui.chk_sleep);
    CHECK(app.model.auto_sleep == false, "checkbox toggled off");
    click_widget(&ui, &app, ui.rad_tur);
    CHECK(app.model.mode == 2, "radio group selected Turbo");
    click_widget(&ui, &app, ui.tg_f);
    CHECK(app.model.unit == 1, "toggle group selected F");
    app.model.brightness = 88;
    app.model.target_temp = 27;
    app.pending_dirty |= WIDGETS_GALLERY_DIRTY_BRIGHTNESS | WIDGETS_GALLERY_DIRTY_TARGET_TEMP;
    pump(&ui, &app);
    save_ppm("gallery_01_controls.ppm");
    uint32_t h1 = fb_checksum();

    /* 2. Switch to Tab 2 (Data & Charts), push a live CPU sample into chart + table + badge */
    app.model.active_tab = 1;
    app.model.cpu_pct = 68;
    app.pending_dirty |= WIDGETS_GALLERY_DIRTY_ACTIVE_TAB | WIDGETS_GALLERY_DIRTY_CPU_PCT;
    pump(&ui, &app);
    save_ppm("gallery_02_data_charts.ppm");
    uint32_t h2 = fb_checksum();
    CHECK(h2 != h1, "tab 2 pixels differ from tab 1");

    /* 3. Switch to Tab 3 (Lists & Accordion), click list-item and accordion header */
    app.model.active_tab = 2;
    app.pending_dirty |= WIDGETS_GALLERY_DIRTY_ACTIVE_TAB;
    pump(&ui, &app);
    click_widget(&ui, &app, ui.li_c6);
    CHECK(app.last_event == WIDGETS_GALLERY_EVT_SELECT_DEVICE && app.last_arg == 2, "list item arg=2");
    save_ppm("gallery_03_lists_accordion.ppm");
    uint32_t h3 = fb_checksum();
    CHECK(h3 != h2, "tab 3 pixels differ from tab 2");

    /* 4. Open modal dialog + toast via real touch click on top-bar Dialog button */
    click_widget(&ui, &app, ui.btn_open_dlg);
    CHECK(app.model.dialog_open == true, "dialog opened via click");
    save_ppm("gallery_04_dialog_overlay.ppm");
    uint32_t h4 = fb_checksum();
    CHECK(h4 != h3, "dialog overlay pixels changed");

    /* Close dialog via real touch click inside modal */
    click_widget(&ui, &app, ui.btn_close_dlg);
    CHECK(app.model.dialog_open == false, "dialog closed via click");

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("OS126-GALLERY PASS frames=%08x,%08x,%08x,%08x events=%u dirty=%u lv_mem=%zu/%zu frag=%u%%\n",
           h1, h2, h3, h4,
           (unsigned)app.event_count,
           (unsigned)ui.dirty_applies,
           mon.total_size - mon.free_size,
           mon.total_size,
           (unsigned)mon.frag_pct);
    lv_deinit();
    return 0;
}
