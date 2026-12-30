/* Freestanding scalar ABI of ../core/kernel_v2.at (AutoOS v2 Microkernel). */
#pragma once
#include <stdint.h>
#include "a2x_c_runtime.h"
#include "observe.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Task states returned by fn_k2_task_state() */
#define K2_STATE_UNUSED   0
#define K2_STATE_READY    1
#define K2_STATE_SLEEP    2
#define K2_STATE_WAIT_Q   3
#define K2_STATE_WAIT_SEM 4
#define K2_STATE_WAIT_MTX 5

/* Core lifecycle & scheduler */
a2x_result fn_k2_reset(int32_t now);
a2x_result fn_k2_clock(void);
a2x_result fn_k2_asleep(void);
a2x_result fn_k2_ready_mask(void);
a2x_result fn_k2_running(void);
a2x_result fn_k2_task_count(void);
a2x_result fn_k2_switches(void);
a2x_result fn_k2_pi_boosts(void);
a2x_result fn_k2_timer_fires(void);

a2x_result fn_k2_task_create(int32_t tid, int32_t prio);
a2x_result fn_k2_task_state(int32_t tid);
a2x_result fn_k2_task_prio(int32_t tid);
a2x_result fn_k2_task_base_prio(int32_t tid);
a2x_result fn_k2_task_result(int32_t tid);
a2x_result fn_k2_task_wakes(int32_t tid);
a2x_result fn_k2_task_wake_tick(int32_t tid);

a2x_result fn_k2_dispatch(void);
a2x_result fn_k2_idle(void);
a2x_result fn_k2_sleep(int32_t tid, int32_t ticks);
a2x_result fn_k2_tick(void);
a2x_result fn_k2_next_deadline(void);
a2x_result fn_k2_advance(int32_t delta);

/* 8 Multi-slot IPC Queues (qid 0..7, cap 1..16) */
a2x_result fn_k2_q_init(int32_t qid, int32_t cap);
a2x_result fn_k2_q_depth(int32_t qid);
a2x_result fn_k2_q_send(int32_t qid, int32_t value, int32_t level);
a2x_result fn_k2_q_recv(int32_t tid, int32_t qid, int32_t ticks);

/* 8 Counting Semaphores (sid 0..7) */
a2x_result fn_k2_sem_init(int32_t sid, int32_t initial, int32_t max_count);
a2x_result fn_k2_sem_count(int32_t sid);
a2x_result fn_k2_sem_give(int32_t sid);
a2x_result fn_k2_sem_take(int32_t tid, int32_t sid, int32_t ticks);

/* 8 Priority-Inheritance Recursive Mutexes (mid 0..7) */
a2x_result fn_k2_mtx_init(int32_t mid);
a2x_result fn_k2_mtx_owner(int32_t mid);
a2x_result fn_k2_mtx_lock(int32_t tid, int32_t mid, int32_t ticks);
a2x_result fn_k2_mtx_unlock(int32_t tid, int32_t mid);

/* 8 Software Timers (tmr 0..7, one-shot or periodic, optional direct queue post) */
a2x_result fn_k2_tmr_start(int32_t tmr, int32_t period, int32_t periodic,
                           int32_t target_qid, int32_t payload);
a2x_result fn_k2_tmr_stop(int32_t tmr);
a2x_result fn_k2_tmr_fires(int32_t tmr);

#ifdef __cplusplus
}
#endif
