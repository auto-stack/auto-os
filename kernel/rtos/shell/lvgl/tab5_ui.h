#pragma once
#include <stdint.h>
#include "lvgl.h"
#include "tab5_ui_gen.h"

#define TAB5_WIDTH  1280
#define TAB5_HEIGHT 720

/* Thin glue wrapping compiler-generated Tab5AppUi (from core/tab5_ui.at via a2lvgl)
 * together with backlight state driven by core/app_shell.at (via a2c). */
typedef struct {
    Tab5AppUi gen;
    int32_t current_backlight;
} Tab5Ui;

int tab5_ui_init(Tab5Ui *ui);
int tab5_ui_pump(Tab5Ui *ui);
uint32_t tab5_ui_apply_dirty(Tab5Ui *ui);
void tab5_ui_widget_center(lv_obj_t *obj, int32_t *x, int32_t *y);
