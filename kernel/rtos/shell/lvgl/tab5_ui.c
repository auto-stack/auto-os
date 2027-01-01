/* Thin bridge binding a2c-generated core/app_shell.at state machine to
 * a2lvgl-generated core/tab5_ui.at static LVGL v9.2.2 UI (zero handwritten widgets). */
#include "tab5_ui.h"
#include "app_port.h"

/* Compile-time contract: a2lvgl event enum must match app_shell.at EVT_* IDs. */
_Static_assert(TAB5_APP_EVT_SPLASH_ENTER == EVT_SPLASH_ENTER, "EVT_SPLASH_ENTER mismatch");
_Static_assert(TAB5_APP_EVT_BRIGHT_INC   == EVT_BRIGHT_INC,   "EVT_BRIGHT_INC mismatch");
_Static_assert(TAB5_APP_EVT_BRIGHT_DEC   == EVT_BRIGHT_DEC,   "EVT_BRIGHT_DEC mismatch");
_Static_assert(TAB5_APP_EVT_THEME_TOGGLE == EVT_THEME_TOGGLE, "EVT_THEME_TOGGLE mismatch");
_Static_assert(TAB5_APP_EVT_SAVE_SETTINGS == EVT_SAVE_SETTINGS, "EVT_SAVE_SETTINGS mismatch");
_Static_assert(TAB5_APP_EVT_SLEEP_NOW    == EVT_SLEEP_NOW,    "EVT_SLEEP_NOW mismatch");

static int32_t checked(a2x_result r)
{
    if (r.trap || app_port_fault) return -9999;
    return r.value;
}

static void on_ui_event(int32_t event_id, int32_t arg, void *ctx)
{
    (void)ctx;
#ifdef OS126_UI_DROP_EVENTS
    (void)event_id;
    (void)arg;
    return;
#else
    (void)fn_app_enqueue(event_id, arg);
#endif
}

static const char *status_tag(int32_t st)
{
    if (st == 1) return "Default";
    if (st == 2) return "Restored";
    if (st == 3) return "Saved";
    return "Init";
}

int tab5_ui_init(Tab5Ui *ui)
{
    ui->current_backlight = 0;
    tab5_app_init(&ui->gen, on_ui_event, ui);
    (void)tab5_ui_apply_dirty(ui);
    return app_port_fault ? -1 : 0;
}

uint32_t tab5_ui_apply_dirty(Tab5Ui *ui)
{
    uint32_t app_mask = (uint32_t)checked(fn_app_take_dirty());
    if (!app_mask) return 0;

    if (app_mask & DIRTY_BACKLIGHT) {
        ui->current_backlight = checked(fn_app_backlight());
    }

    uint32_t ui_mask = 0;
    Tab5AppModel model;
    tab5_app_model_defaults(&model);

    if (app_mask & DIRTY_SCREEN) {
        model.screen = checked(fn_app_screen());
        ui_mask |= TAB5_APP_DIRTY_SCREEN;
    }
    if (app_mask & DIRTY_BRIGHT) {
        model.brightness = checked(fn_app_brightness());
        ui_mask |= TAB5_APP_DIRTY_BRIGHTNESS;
    }
    if (app_mask & DIRTY_THEME) {
        model.dark_mode = checked(fn_app_theme()) != 0;
        ui_mask |= TAB5_APP_DIRTY_DARK_MODE;
    }
    if (app_mask & DIRTY_STATUS) {
        model.status_text = status_tag(checked(fn_app_settings_status()));
        model.wake_count = checked(fn_app_wake_count());
        ui_mask |= TAB5_APP_DIRTY_STATUS_TEXT | TAB5_APP_DIRTY_WAKE_COUNT;
    }

    if (ui_mask) {
        (void)tab5_app_apply_dirty(&ui->gen, &model, ui_mask);
    }
    return app_mask;
}

int tab5_ui_pump(Tab5Ui *ui)
{
    int processed = 0;
    for (int i = 0; i < 16; ++i) {
        int32_t ev = checked(fn_app_step());
        if (ev < 0) return ev;
        if (ev == 0) break;
        ++processed;
    }
    (void)tab5_ui_apply_dirty(ui);
    return processed;
}

void tab5_ui_widget_center(lv_obj_t *obj, int32_t *x, int32_t *y)
{
    lv_obj_update_layout(lv_screen_active());
    lv_area_t area;
    lv_obj_get_coords(obj, &area);
    *x = (area.x1 + area.x2) / 2;
    *y = (area.y1 + area.y2) / 2;
}
