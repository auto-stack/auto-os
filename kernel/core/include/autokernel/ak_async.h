/* AutoKernel Core: Stackless Coroutine / Poll State-Machine Executor.
 *
 * Bridges the concurrency spectrum across AutoKernel:
 *  - MCU RTOS: Runs ultra-lightweight zero-stack async tasks (UI / Sensor / Wi-Fi / NVS)
 *    with deterministic O(1) priority bitmap scheduling (no ad-hoc task_blocked[] arrays!).
 *  - MMU Framekernel: Mirrors the exact Poll + Waker + Completion Ring contract used by
 *    user-space green-thread runtimes and Auto language stackless coroutines. */
#ifndef AUTOKERNEL_AK_ASYNC_H
#define AUTOKERNEL_AK_ASYNC_H

#include "ak_types.h"
#include "ak_time.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AK_ASYNC_MAX_TASKS 32u

typedef enum {
    AK_POLL_PENDING = 0, /* Task yielded awaiting waker or deadline */
    AK_POLL_READY   = 1, /* Task finished its current unit / completed */
    AK_POLL_FAULT   = 2  /* Task encountered an unrecoverable error */
} ak_poll_t;

struct ak_executor;

typedef struct {
    struct ak_executor *exec;
    uint8_t             task_id;
    uint8_t             reserved[3];
    uint32_t            wake_token;
} ak_waker_t;

typedef ak_poll_t (*ak_poll_fn)(void *state, ak_waker_t *waker, ak_ns_t now_ns);

typedef struct {
    ak_poll_fn poll;
    void      *state;
    ak_ns_t    deadline_ns; /* AK_DEADLINE_NONE if not sleeping on timer */
    uint8_t    priority;    /* 0 (lowest) .. 31 (highest) */
    uint8_t    active;
    uint8_t    completed;
    uint8_t    faulted;
    uint32_t   polls;
    uint32_t   wakes;
} ak_async_slot_t;

typedef struct ak_executor {
    ak_async_slot_t tasks[AK_ASYNC_MAX_TASKS];
    uint32_t        ready_mask;   /* Bit i = task i is ready to be polled */
    uint32_t        active_mask;  /* Bit i = slot i is allocated */
    uint32_t        total_polls;
    uint32_t        total_wakes;
} ak_executor_t;

void        ak_exec_init(ak_executor_t *exec);
int32_t     ak_exec_spawn(ak_executor_t *exec, uint8_t priority, ak_poll_fn poll, void *state);
ak_status_t ak_exec_wake(ak_executor_t *exec, uint8_t task_id);
ak_status_t ak_exec_set_deadline(ak_executor_t *exec, uint8_t task_id, ak_ns_t deadline_ns);
void        ak_waker_wake(ak_waker_t *waker);

/* Wake any tasks whose deadline <= now_ns, then poll highest-priority ready tasks
 * up to max_steps (returns number of polls executed). */
uint32_t    ak_exec_run(ak_executor_t *exec, ak_ns_t now_ns, uint32_t max_steps);

/* Tickless query: returns earliest pending deadline across all waiting tasks,
 * or AK_DEADLINE_NONE if no timers are armed (or 0 if a task is immediately ready). */
ak_ns_t     ak_exec_next_deadline(const ak_executor_t *exec, ak_ns_t now_ns);

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_AK_ASYNC_H */
