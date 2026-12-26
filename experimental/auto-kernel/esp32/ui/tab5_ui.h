#pragma once
#include <stdint.h>
#include "lvgl.h"

#define TAB5_WIDTH  1280
#define TAB5_HEIGHT 720

/* Static widget handles built once at startup (D-MCU-03 zero-rebuild pattern). */
typedef struct {
    lv_obj_t *splash_root;
    lv_obj_t *splash_card;
    lv_obj_t *splash_title;
    lv_obj_t *splash_sub;
    lv_obj_t *btn_enter;

    lv_obj_t *ctrl_root;
    lv_obj_t *ctrl_card;
    lv_obj_t *lbl_header;
    lv_obj_t *lbl_status;
    lv_obj_t *lbl_bright;
    lv_obj_t *bar_bright;
    lv_obj_t *btn_dec;
    lv_obj_t *btn_inc;
    lv_obj_t *btn_theme;
    lv_obj_t *lbl_theme;
    lv_obj_t *btn_save;
    lv_obj_t *btn_sleep;

    lv_obj_t *sleep_root;

    int32_t current_backlight;
    uint32_t dirty_applies;
} Tab5Ui;

int tab5_ui_init(Tab5Ui *ui);
int tab5_ui_pump(Tab5Ui *ui);
uint32_t tab5_ui_apply_dirty(Tab5Ui *ui);
void tab5_ui_widget_center(lv_obj_t *obj, int32_t *x, int32_t *y);
