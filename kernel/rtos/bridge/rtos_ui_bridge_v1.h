/* Freestanding AutoOS RTOS Kernel (core/kernel.at) + AutoUI LVGL (core/tab5_suite.at)
 * Unified Multi-Task Bridge.
 *
 * Strictly freestanding C11: zero <stdio.h>, zero <stdlib.h>, zero FreeRTOS.
 * Routes every LVGL widget click, timer tick, and external input event through
 * AutoOS kernel IPC (fn_send -> Task 2 high-priority wake -> fn_dispatch == 2),
 * while scheduling Task 1 (low-priority periodic housekeeping) via fn_sleep and
 * entering tickless idle (fn_idle / fn_advance) when both tasks are blocked. */
#ifndef AUTOOS_RTOS_UI_BRIDGE_H
#define AUTOOS_RTOS_UI_BRIDGE_H

#include <stdbool.h>
#include <stdint.h>
#include "kernel.h"
#include "app_gen.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AUTOOS_TASK_BG 1
#define AUTOOS_TASK_UI 2

#define AUTOOS_IPC_STAGE_CAP 32u

/* Pack (event_id in [0..127], signed 16-bit arg) into nonnegative 31-bit i32
 * accepted by core/kernel.at fn_send(value >= 0, level). */
static inline int32_t autoos_ipc_pack(int32_t event_id, int32_t arg)
{
    uint32_t e = ((uint32_t)event_id) & 0x7fu;
    uint32_t a = ((uint32_t)arg) & 0xffffu;
    return (int32_t)((e << 16u) | a);
}

static inline int32_t autoos_ipc_unpack_evt(int32_t packed)
{
    return (int32_t)(((uint32_t)packed >> 16u) & 0x7fu);
}

static inline int32_t autoos_ipc_unpack_arg(int32_t packed)
{
    return (int32_t)(int16_t)((uint32_t)packed & 0xffffu);
}

struct AutoOsRtosUi;
typedef void (*AutoOsBgHook)(struct AutoOsRtosUi *rtos, void *ctx);

typedef struct {
    uint32_t ipc_direct_sends;
    uint32_t ipc_queued_sends;
    uint32_t ipc_staged_sends;
    uint32_t ipc_dropped;
    uint32_t ipc_delivered;
    uint32_t task2_runs;
    uint32_t task2_timeouts;
    uint32_t task1_runs;
    uint32_t idle_entries;
    uint32_t tickless_jumps;
    uint32_t total_ticks;
    uint32_t kernel_traps;
} AutoOsRtosStats;

typedef struct AutoOsRtosUi {
    AppModel model;
    AppUi ui;
    AutoOsRtosStats stats;

    /* Scheduler configuration (in 1ms ticks) */
    int32_t ui_timeout_ticks;
    int32_t bg_period_ticks;

    /* Task block state mirroring core/kernel.at TCBs 1 & 2 */
    bool task1_blocked;
    bool task2_blocked;
    bool initialized;

    /* Overflow staging ring when kernel.at 2-slot FIFO is momentarily full
     * during rapid UI bursts; drained back into fn_send as soon as depth < 2. */
    int32_t stage_buf[AUTOOS_IPC_STAGE_CAP];
    uint32_t stage_head;
    uint32_t stage_tail;
    uint32_t stage_count;

    /* Optional Task 1 low-priority background hook */
    AutoOsBgHook bg_hook;
    void *bg_ctx;
} AutoOsRtosUi;

/* Global foreign fault latch set by ace_foreign_fail() if kernel traps. */
extern volatile int32_t autoos_foreign_fault;

/* Initialize core/kernel.at + core/tab5_suite.at unified multi-task runtime.
 * lv_init() and display creation must already be completed by caller.
 * Returns 0 on success, negative on kernel trap or invalid config. */
int32_t autoos_rtos_ui_init(AutoOsRtosUi *rtos,
                            int32_t ui_timeout_ticks,
                            int32_t bg_period_ticks,
                            AutoOsBgHook bg_hook,
                            void *bg_ctx);

/* Post an AutoUI event into the AutoOS kernel IPC queue (fn_send).
 * Can be called from LVGL callbacks, touch drivers, or application code. */
int32_t autoos_rtos_ui_post(AutoOsRtosUi *rtos, int32_t event_id, int32_t arg);

/* Advance logical time by dt_ms (1 tick = 1 ms), run AutoOS fn_tick/fn_advance
 * and fn_dispatch() multi-task scheduler until both tasks block in idle.
 * Returns number of task dispatches executed during this step. */
int32_t autoos_rtos_ui_step(AutoOsRtosUi *rtos, uint32_t dt_ms);

/* Query current kernel asleep state (fn_asleep() == 1). */
bool autoos_rtos_ui_is_idle(AutoOsRtosUi *rtos);

/* Query AutoOS kernel wake counts for Task 1 (BG) and Task 2 (UI). */
int32_t autoos_rtos_ui_task_wakes(AutoOsRtosUi *rtos, int32_t task_id);

/* Query AutoOS kernel IPC queue depth (0..2). */
int32_t autoos_rtos_ui_queue_depth(AutoOsRtosUi *rtos);

/* Cleanly release LVGL timers/resources owned by the unified bridge. */
void autoos_rtos_ui_deinit(AutoOsRtosUi *rtos);

#ifdef __cplusplus
}
#endif

#endif /* AUTOOS_RTOS_UI_BRIDGE_H */
