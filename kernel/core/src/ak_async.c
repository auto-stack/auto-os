/* AutoKernel Core: Freestanding O(1) Priority Stackless Coroutine Executor. */
#include "autokernel/ak_async.h"

void ak_exec_init(ak_executor_t *exec)
{
    if (!exec) {
        return;
    }
    uint8_t *raw = (uint8_t *)exec;
    for (size_t i = 0u; i < sizeof(*exec); ++i) {
        raw[i] = 0u;
    }
    for (uint32_t i = 0u; i < AK_ASYNC_MAX_TASKS; ++i) {
        exec->tasks[i].deadline_ns = AK_DEADLINE_NONE;
    }
}

int32_t ak_exec_spawn(ak_executor_t *exec, uint8_t priority, ak_poll_fn poll, void *state)
{
    if (!exec || !poll || priority > 31u) {
        return (int32_t)AK_EINVAL;
    }
    for (uint32_t i = 0u; i < AK_ASYNC_MAX_TASKS; ++i) {
        if ((exec->active_mask & (1u << i)) == 0u) {
            ak_async_slot_t *s = &exec->tasks[i];
            s->poll = poll;
            s->state = state;
            s->deadline_ns = AK_DEADLINE_NONE;
            s->priority = priority;
            s->active = 1u;
            s->completed = 0u;
            s->faulted = 0u;
            s->polls = 0u;
            s->wakes = 1u;
            exec->active_mask |= (1u << i);
            exec->ready_mask |= (1u << i);
            exec->total_wakes += 1u;
            return (int32_t)i;
        }
    }
    return (int32_t)AK_ENOMEM;
}

ak_status_t ak_exec_wake(ak_executor_t *exec, uint8_t task_id)
{
    if (!exec || task_id >= AK_ASYNC_MAX_TASKS) {
        return AK_EINVAL;
    }
    if ((exec->active_mask & (1u << task_id)) == 0u) {
        return AK_EINVAL;
    }
    ak_async_slot_t *s = &exec->tasks[task_id];
    if (s->completed || s->faulted) {
        return AK_EAGAIN;
    }
    if ((exec->ready_mask & (1u << task_id)) == 0u) {
        exec->ready_mask |= (1u << task_id);
        s->wakes += 1u;
        exec->total_wakes += 1u;
    }
    return AK_OK;
}

ak_status_t ak_exec_set_deadline(ak_executor_t *exec, uint8_t task_id, ak_ns_t deadline_ns)
{
    if (!exec || task_id >= AK_ASYNC_MAX_TASKS) {
        return AK_EINVAL;
    }
    if ((exec->active_mask & (1u << task_id)) == 0u) {
        return AK_EINVAL;
    }
    exec->tasks[task_id].deadline_ns = deadline_ns;
    return AK_OK;
}

void ak_waker_wake(ak_waker_t *waker)
{
    if (!waker || !waker->exec) {
        return;
    }
    (void)ak_exec_wake(waker->exec, waker->task_id);
}

static int32_t ak_exec_pick_highest_ready(const ak_executor_t *exec)
{
    uint32_t mask = exec->ready_mask & exec->active_mask;
    if (mask == 0u) {
        return -1;
    }
    int32_t best_id = -1;
    int32_t best_prio = -1;
    for (uint32_t i = 0u; i < AK_ASYNC_MAX_TASKS; ++i) {
        if ((mask & (1u << i)) != 0u) {
            int32_t p = (int32_t)exec->tasks[i].priority;
            if (p > best_prio) {
                best_prio = p;
                best_id = (int32_t)i;
            }
        }
    }
    return best_id;
}

uint32_t ak_exec_run(ak_executor_t *exec, ak_ns_t now_ns, uint32_t max_steps)
{
    if (!exec || max_steps == 0u) {
        return 0u;
    }

    /* Wake all sleeping tasks whose deadline has been reached. */
    uint32_t active = exec->active_mask;
    for (uint32_t i = 0u; i < AK_ASYNC_MAX_TASKS; ++i) {
        if ((active & (1u << i)) != 0u) {
            ak_async_slot_t *s = &exec->tasks[i];
            if (!s->completed && !s->faulted && s->deadline_ns != AK_DEADLINE_NONE &&
                ak_ns_reached(now_ns, s->deadline_ns)) {
                s->deadline_ns = AK_DEADLINE_NONE;
                (void)ak_exec_wake(exec, (uint8_t)i);
            }
        }
    }

    uint32_t ran = 0u;
    while (ran < max_steps) {
        int32_t tid = ak_exec_pick_highest_ready(exec);
        if (tid < 0) {
            break;
        }
        ak_async_slot_t *s = &exec->tasks[(uint32_t)tid];
        /* Clear ready bit BEFORE polling so self-wake or ISR-wake during poll is preserved. */
        exec->ready_mask &= ~(1u << (uint32_t)tid);
        s->polls += 1u;
        exec->total_polls += 1u;

        ak_waker_t waker = { exec, (uint8_t)tid, { 0u, 0u, 0u }, s->wakes };
        ak_poll_t res = s->poll(s->state, &waker, now_ns);
        if (res == AK_POLL_READY) {
            s->completed = 1u;
            s->deadline_ns = AK_DEADLINE_NONE;
            exec->active_mask &= ~(1u << (uint32_t)tid);
            exec->ready_mask &= ~(1u << (uint32_t)tid);
        } else if (res == AK_POLL_FAULT) {
            s->faulted = 1u;
            s->deadline_ns = AK_DEADLINE_NONE;
            exec->ready_mask &= ~(1u << (uint32_t)tid);
        }
        ran += 1u;
    }
    return ran;
}

ak_ns_t ak_exec_next_deadline(const ak_executor_t *exec, ak_ns_t now_ns)
{
    if (!exec) {
        return AK_DEADLINE_NONE;
    }
    if ((exec->ready_mask & exec->active_mask) != 0u) {
        return 0u;
    }
    ak_ns_t earliest = AK_DEADLINE_NONE;
    for (uint32_t i = 0u; i < AK_ASYNC_MAX_TASKS; ++i) {
        if ((exec->active_mask & (1u << i)) != 0u) {
            const ak_async_slot_t *s = &exec->tasks[i];
            if (!s->completed && !s->faulted && s->deadline_ns != AK_DEADLINE_NONE) {
                ak_ns_t rem = ak_ns_remaining(now_ns, s->deadline_ns);
                earliest = ak_deadline_min(earliest, rem);
            }
        }
    }
    return earliest;
}
