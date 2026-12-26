/* Portable LVGL v9.2.2 UI adapter for M5Stack Tab5 (1280x720) & Linux/Windows host.
 * All state transitions live in core/app_shell.at (compiled via a2c).
 * Callbacks only enqueue integer event IDs; updates apply dirty bitmasks in place. */
#include "tab5_ui.h"
#include "app_port.h"

static int32_t checked(a2x_result r)
{
    if (r.trap || app_port_fault) return -9999;
    return r.value;
}

static void on_button_click(lv_event_t *e)
{
#ifdef OS126_UI_DROP_EVENTS
    (void)e;
    return;
#else
    int32_t evt = (int32_t)(intptr_t)lv_event_get_user_data(e);
    (void)fn_app_enqueue(evt, 0);
#endif
}

static lv_obj_t *make_button(lv_obj_t *parent, const char *text, int32_t w, int32_t h,
                             uint32_t bg_hex, int32_t event_id, lv_obj_t **out_label)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_set_size(btn, w, h);
    lv_obj_set_style_bg_color(btn, lv_color_hex(bg_hex), 0);
    lv_obj_set_style_bg_opa(btn, LV_OPA_COVER, 0);
    lv_obj_set_style_radius(btn, 14, 0);
    lv_obj_add_event_cb(btn, on_button_click, LV_EVENT_CLICKED, (void *)(intptr_t)event_id);

    lv_obj_t *lbl = lv_label_create(btn);
    lv_label_set_text(lbl, text);
    lv_obj_set_style_text_color(lbl, lv_color_hex(0xffffff), 0);
    lv_obj_center(lbl);
    if (out_label) *out_label = lbl;
    return btn;
}

static void apply_theme(Tab5Ui *ui, int32_t dark)
{
    uint32_t bg = dark ? 0x101826u : 0xf2f5f9u;
    uint32_t card = dark ? 0x1d293du : 0xffffffu;
    uint32_t fg = dark ? 0xf8fafcu : 0x0f172au;
    uint32_t muted = dark ? 0x94a3b8u : 0x475569u;

    lv_obj_set_style_bg_color(ui->ctrl_root, lv_color_hex(bg), 0);
    lv_obj_set_style_bg_color(ui->ctrl_card, lv_color_hex(card), 0);
    lv_obj_set_style_text_color(ui->lbl_header, lv_color_hex(fg), 0);
    lv_obj_set_style_text_color(ui->lbl_bright, lv_color_hex(fg), 0);
    lv_obj_set_style_text_color(ui->lbl_status, lv_color_hex(muted), 0);
    lv_label_set_text(ui->lbl_theme, dark ? "Theme: Dark" : "Theme: Light");
}

static void apply_status(Tab5Ui *ui)
{
    int32_t st = checked(fn_app_settings_status());
    int32_t wakes = checked(fn_app_wake_count());
    const char *tag = "Init";
    if (st == 1) tag = "Default";
    else if (st == 2) tag = "Restored";
    else if (st == 3) tag = "Saved";
    lv_label_set_text_fmt(ui->lbl_status, "Settings: %s  |  Wakes: %d", tag, (int)wakes);
}

static void apply_brightness(Tab5Ui *ui)
{
    int32_t b = checked(fn_app_brightness());
    lv_bar_set_value(ui->bar_bright, b, LV_ANIM_OFF);
    lv_label_set_text_fmt(ui->lbl_bright, "Brightness: %d%%", (int)b);
}

int tab5_ui_init(Tab5Ui *ui)
{
    ui->current_backlight = 0;
    ui->dirty_applies = 0;

    /* 1. Splash screen */
    ui->splash_root = lv_obj_create(NULL);
    lv_obj_set_style_bg_color(ui->splash_root, lv_color_hex(0x0b1220u), 0);
    lv_obj_set_style_bg_opa(ui->splash_root, LV_OPA_COVER, 0);

    ui->splash_card = lv_obj_create(ui->splash_root);
    lv_obj_remove_flag(ui->splash_card, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(ui->splash_card, 680, 380);
    lv_obj_center(ui->splash_card);
    lv_obj_set_style_bg_color(ui->splash_card, lv_color_hex(0x162238u), 0);
    lv_obj_set_style_border_color(ui->splash_card, lv_color_hex(0x2563ebu), 0);
    lv_obj_set_style_border_width(ui->splash_card, 2, 0);
    lv_obj_set_style_radius(ui->splash_card, 24, 0);
    lv_obj_set_flex_flow(ui->splash_card, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(ui->splash_card, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_row(ui->splash_card, 28, 0);

    ui->splash_title = lv_label_create(ui->splash_card);
    lv_label_set_text(ui->splash_title, "AutoOS Tab5");
    lv_obj_set_style_text_font(ui->splash_title, &lv_font_montserrat_32, 0);
    lv_obj_set_style_text_color(ui->splash_title, lv_color_hex(0xf8fafcu), 0);

    ui->splash_sub = lv_label_create(ui->splash_card);
    lv_label_set_text(ui->splash_sub, "Auto RTOS + LVGL v9.2.2  (ESP32-P4 1280x720)");
    lv_obj_set_style_text_font(ui->splash_sub, &lv_font_montserrat_16, 0);
    lv_obj_set_style_text_color(ui->splash_sub, lv_color_hex(0x93c5fdu), 0);

    ui->btn_enter = make_button(ui->splash_card, "Enter Control", 260, 72, 0x2563ebu, EVT_SPLASH_ENTER, NULL);

    /* 2. Control & settings screen */
    ui->ctrl_root = lv_obj_create(NULL);
    lv_obj_set_style_bg_opa(ui->ctrl_root, LV_OPA_COVER, 0);

    ui->ctrl_card = lv_obj_create(ui->ctrl_root);
    lv_obj_remove_flag(ui->ctrl_card, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(ui->ctrl_card, 960, 520);
    lv_obj_center(ui->ctrl_card);
    lv_obj_set_style_radius(ui->ctrl_card, 24, 0);
    lv_obj_set_style_border_width(ui->ctrl_card, 1, 0);
    lv_obj_set_style_border_color(ui->ctrl_card, lv_color_hex(0x334155u), 0);
    lv_obj_set_flex_flow(ui->ctrl_card, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(ui->ctrl_card, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_all(ui->ctrl_card, 32, 0);

    ui->lbl_header = lv_label_create(ui->ctrl_card);
    lv_label_set_text(ui->lbl_header, "AutoOS Tab5 Control");
    lv_obj_set_style_text_font(ui->lbl_header, &lv_font_montserrat_32, 0);

    ui->lbl_status = lv_label_create(ui->ctrl_card);
    lv_obj_set_style_text_font(ui->lbl_status, &lv_font_montserrat_16, 0);

    ui->lbl_bright = lv_label_create(ui->ctrl_card);
    lv_obj_set_style_text_font(ui->lbl_bright, &lv_font_montserrat_24, 0);

    ui->bar_bright = lv_bar_create(ui->ctrl_card);
    lv_obj_set_size(ui->bar_bright, 760, 28);
    lv_bar_set_range(ui->bar_bright, 0, 100);
    lv_obj_set_style_bg_color(ui->bar_bright, lv_color_hex(0x334155u), 0);
    lv_obj_set_style_bg_color(ui->bar_bright, lv_color_hex(0x38bdf8u), LV_PART_INDICATOR);

    lv_obj_t *row_bright = lv_obj_create(ui->ctrl_card);
    lv_obj_remove_flag(row_bright, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(row_bright, 760, 76);
    lv_obj_set_style_pad_all(row_bright, 0, 0);
    lv_obj_set_style_bg_opa(row_bright, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(row_bright, 0, 0);
    lv_obj_set_flex_flow(row_bright, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row_bright, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    ui->btn_dec = make_button(row_bright, "Brightness -", 240, 64, 0x475569u, EVT_BRIGHT_DEC, NULL);
    ui->btn_inc = make_button(row_bright, "Brightness +", 240, 64, 0x0284c7u, EVT_BRIGHT_INC, NULL);

    lv_obj_t *row_act = lv_obj_create(ui->ctrl_card);
    lv_obj_remove_flag(row_act, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(row_act, 840, 76);
    lv_obj_set_style_pad_all(row_act, 0, 0);
    lv_obj_set_style_bg_opa(row_act, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(row_act, 0, 0);
    lv_obj_set_flex_flow(row_act, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row_act, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    ui->btn_theme = make_button(row_act, "Theme: Light", 240, 64, 0x6366f1u, EVT_THEME_TOGGLE, &ui->lbl_theme);
    ui->btn_save  = make_button(row_act, "Save", 200, 64, 0x16a34au, EVT_SAVE_SETTINGS, NULL);
    ui->btn_sleep = make_button(row_act, "Light-Sleep", 240, 64, 0xd97706u, EVT_SLEEP_NOW, NULL);

    /* 3. Sleep screen (blank black) */
    ui->sleep_root = lv_obj_create(NULL);
    lv_obj_set_style_bg_color(ui->sleep_root, lv_color_hex(0x000000u), 0);
    lv_obj_set_style_bg_opa(ui->sleep_root, LV_OPA_COVER, 0);

    tab5_ui_apply_dirty(ui);
    return app_port_fault ? -1 : 0;
}

uint32_t tab5_ui_apply_dirty(Tab5Ui *ui)
{
    uint32_t mask = (uint32_t)checked(fn_app_take_dirty());
    if (!mask) return 0;
    ++ui->dirty_applies;
    if (mask & DIRTY_BRIGHT) apply_brightness(ui);
    if (mask & DIRTY_THEME) apply_theme(ui, checked(fn_app_theme()));
    if (mask & DIRTY_STATUS) apply_status(ui);
    if (mask & DIRTY_BACKLIGHT) ui->current_backlight = checked(fn_app_backlight());
    if (mask & DIRTY_SCREEN) {
        int32_t scr = checked(fn_app_screen());
        if (scr == 0) lv_screen_load(ui->splash_root);
        else if (scr == 1) lv_screen_load(ui->ctrl_root);
        else lv_screen_load(ui->sleep_root);
    }
    return mask;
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
