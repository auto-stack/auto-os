#pragma once
#include <stdint.h>
#include "a2x_c_runtime.h"

#define APP_RAM_SLOTS   64
#define APP_NV_BASE     64
#define APP_NV_WORDS    4
#define APP_TOTAL_SLOTS (APP_NV_BASE + APP_NV_WORDS)

#define EVT_SPLASH_ENTER   1
#define EVT_BRIGHT_INC     2
#define EVT_BRIGHT_DEC     3
#define EVT_THEME_TOGGLE   4
#define EVT_SAVE_SETTINGS  5
#define EVT_SLEEP_NOW      6
#define EVT_RTC_WAKE       7

#define DIRTY_SCREEN    (1u << 0)
#define DIRTY_BRIGHT    (1u << 1)
#define DIRTY_THEME     (1u << 2)
#define DIRTY_STATUS    (1u << 3)
#define DIRTY_BACKLIGHT (1u << 4)

typedef int (*tab5_nv_commit_fn)(const int32_t record[APP_NV_WORDS]);

extern volatile int32_t app_port_fault;
extern volatile uint32_t app_nv_commits;

void app_port_reset_ram(void);
void app_port_set_nvram(const int32_t record[APP_NV_WORDS]);
void app_port_get_nvram(int32_t record[APP_NV_WORDS]);
void app_port_set_commit_hook(tab5_nv_commit_fn hook);

/* Generated Auto functions from core/app_shell.at (via a2c). */
extern a2x_result fn_app_init(int32_t now);
extern a2x_result fn_app_load_settings(void);
extern a2x_result fn_app_save_settings(void);
extern a2x_result fn_app_enqueue(int32_t evt, int32_t arg);
extern a2x_result fn_app_step(void);
extern a2x_result fn_app_tick(void);
extern a2x_result fn_app_next_deadline(void);
extern a2x_result fn_app_take_dirty(void);
extern a2x_result fn_app_screen(void);
extern a2x_result fn_app_backlight(void);
extern a2x_result fn_app_brightness(void);
extern a2x_result fn_app_theme(void);
extern a2x_result fn_app_settings_status(void);
extern a2x_result fn_app_wake_count(void);
extern a2x_result fn_app_queue_depth(void);
extern a2x_result fn_app_queue_drops(void);
extern a2x_result fn_app_processed(void);
