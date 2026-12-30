/* Freestanding AutoOS v2 Microkernel (core/kernel_v2.at) + AutoUI LVGL Unified Bridge.
 *
 * Strictly freestanding C11: zero <stdio.h>, zero <stdlib.h>, zero FreeRTOS.
 * Runs 5 concurrent AutoOS v2 tasks over native kernel IPC primitives:
 *   - Task 4 (prio 24): High-priority UI Render & Event Task (Q0 cap=16, MTX0)
 *   - Task 3 (prio 18): Fast Hardware Actuator Task (Q2 cap=8 -> signals SEM0 / Q4)
 *   - Task 5 (prio 14): ESP32-C6 Wireless Coprocessor Manager (Q4 cap=8, MTX0 w/ PIP)
 *   - Task 2 (prio 10): Periodic Sensor & Telemetry Task (TMR0 1000ms -> Q1, MTX0 w/ PIP)
 *   - Task 1 (prio  4): Low-priority Background NVS Persistence Task (SEM0 infinite wait) */
#ifndef AUTOOS_RTOS_UI_BRIDGE_V2_H
#define AUTOOS_RTOS_UI_BRIDGE_V2_H

#include <stdbool.h>
#include <stdint.h>
#include "kernel_v2.h"
#include "app_gen.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Static Task IDs (1..16) & Priorities (1..31) */
#define K2_TASK_NVS       1
#define K2_TASK_SENSOR    2
#define K2_TASK_ACTUATOR  3
#define K2_TASK_UI        4
#define K2_TASK_WIFI      5

#define K2_PRIO_NVS       4
#define K2_PRIO_SENSOR    10
#define K2_PRIO_WIFI      14
#define K2_PRIO_ACTUATOR  18
#define K2_PRIO_UI        24

/* Kernel IPC Objects */
#define K2_Q_UI_EVENTS    0  /* cap=16: touch, click, timer events -> Task 4 */
#define K2_Q_SENSOR       1  /* cap=4:  TMR0 1000ms ticks -> Task 2 */
#define K2_Q_ACTUATOR     2  /* cap=8:  actuator update notices -> Task 3 */
#define K2_Q_HEARTBEAT    3  /* cap=4:  TMR1 10000ms telemetry -> Task 2 */
#define K2_Q_WIFI_REQ     4  /* cap=8:  Wi-Fi/C6 SDIO commands -> Task 5 */

#define K2_SEM_NVS_FLUSH  0  /* binary/counting semaphore waking Task 1 */
#define K2_MTX_MODEL      0  /* Priority-Inheritance mutex guarding AppModel */

#define K2_TMR_SENSOR     0  /* periodic 1000ms -> Q_SENSOR */
#define K2_TMR_HEARTBEAT  1  /* periodic 10000ms -> Q_HEARTBEAT */

/* ESP32-C6 Wi-Fi Task 5 IPC Command Codes (sent over K2_Q_WIFI_REQ) */
#define K2_WIFI_CMD_POWER_ON   1
#define K2_WIFI_CMD_POWER_OFF  2
#define K2_WIFI_CMD_SCAN       3
#define K2_WIFI_CMD_CONNECT    4
#define K2_WIFI_CMD_DISCONNECT 5
#define K2_WIFI_CMD_ANT_CHANGE 6
#define K2_WIFI_CMD_POLL       7

static inline int32_t k2_ipc_pack(int32_t event_id, int32_t arg)
{
    uint32_t e = ((uint32_t)event_id) & 0x7fu;
    uint32_t a = ((uint32_t)arg) & 0xffffu;
    return (int32_t)((e << 16u) | a);
}

static inline int32_t k2_ipc_unpack_evt(int32_t packed)
{
    return (int32_t)(((uint32_t)packed >> 16u) & 0x7fu);
}

static inline int32_t k2_ipc_unpack_arg(int32_t packed)
{
    return (int32_t)(int16_t)((uint32_t)packed & 0xffffu);
}

struct AutoOsV2Ui;
typedef void (*AutoOsV2Hook)(struct AutoOsV2Ui *rtos, void *ctx);
typedef void (*AutoOsV2WifiHook)(struct AutoOsV2Ui *rtos, int32_t cmd, void *ctx);

typedef struct {
    AutoOsV2Hook actuator_hook;   /* Task 3 (prio 18): LEDC / ES8388 / PPA / C6 dispatch */
    AutoOsV2WifiHook wifi_hook;   /* Task 5 (prio 14): ESP32-C6 SDIO2 Wi-Fi manager (under MTX_MODEL) */
    AutoOsV2Hook sensor_hook;     /* Task 2 (prio 10): BMI270 / RX8130CE / INA226 / PSRAM */
    AutoOsV2Hook nvs_hook;        /* Task 1 (prio  4): background Flash NVS commit */
    AutoOsV2Hook heartbeat_hook;  /* 10s telemetry log callback */
    void *ctx;
} AutoOsV2Hooks;

typedef struct {
    uint32_t ui_runs;
    uint32_t actuator_runs;
    uint32_t wifi_runs;
    uint32_t sensor_runs;
    uint32_t nvs_runs;
    uint32_t heartbeats;
    uint32_t ipc_sent;
    uint32_t ipc_delivered;
    uint32_t ipc_dropped;
    uint32_t idle_entries;
    uint32_t tickless_jumps;
    uint32_t total_ticks;
    uint32_t kernel_traps;
} AutoOsV2Stats;

typedef struct AutoOsV2Ui {
    AppModel model;
    AppUi ui;
    AutoOsV2Hooks hooks;
    AutoOsV2Stats stats;
    int32_t ui_timeout_ticks;
    int32_t sensor_period_ticks;
    bool initialized;
    bool task_blocked[6]; /* indices 1..5 */
    bool ui_waiting_mtx;
    int32_t pending_ui_msg;
    /* Freestanding static string storage for textarea/input virtual-keyboard edits */
    char str_note[160];
    char str_wifi_ssid[64];
    char str_wifi_pass[64];
} AutoOsV2Ui;

extern volatile int32_t autoos_v2_foreign_fault;

int32_t autoos_v2_ui_init(AutoOsV2Ui *rtos,
                          int32_t ui_timeout_ticks,
                          int32_t sensor_period_ticks,
                          const AutoOsV2Hooks *hooks);

int32_t autoos_v2_ui_post(AutoOsV2Ui *rtos, int32_t event_id, int32_t arg);
int32_t autoos_v2_ui_post_str(AutoOsV2Ui *rtos, int32_t event_id, const char *str_arg);
int32_t autoos_v2_ui_notify_actuator(AutoOsV2Ui *rtos, int32_t code);
int32_t autoos_v2_ui_wifi_cmd(AutoOsV2Ui *rtos, int32_t cmd);
int32_t autoos_v2_ui_request_nvs(AutoOsV2Ui *rtos);
int32_t autoos_v2_ui_step(AutoOsV2Ui *rtos, uint32_t dt_ms);

bool autoos_v2_ui_is_idle(AutoOsV2Ui *rtos);
int32_t autoos_v2_ui_next_deadline(AutoOsV2Ui *rtos);
int32_t autoos_v2_ui_task_wakes(AutoOsV2Ui *rtos, int32_t tid);
int32_t autoos_v2_ui_switches(AutoOsV2Ui *rtos);
int32_t autoos_v2_ui_pi_boosts(AutoOsV2Ui *rtos);
int32_t autoos_v2_ui_timer_fires(AutoOsV2Ui *rtos);
void autoos_v2_ui_deinit(AutoOsV2Ui *rtos);

#ifdef __cplusplus
}
#endif

#endif /* AUTOOS_RTOS_UI_BRIDGE_V2_H */
