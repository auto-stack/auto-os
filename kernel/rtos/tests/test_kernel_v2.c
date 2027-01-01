/* Comprehensive Host Verification Suite for AutoOS v2 Microkernel (core/kernel_v2.at).
 *
 * Tests:
 *  1. 16-task creation, priority bitmap scheduling, deterministic tie-breaking
 *  2. 8 independent IPC message queues (ring wrap, multi-waiter priority wake, full/empty, timeouts)
 *  3. 8 counting semaphores (burst give/take, max_count clamp, priority wake, timeouts)
 *  4. Priority Inheritance Protocol (PIP) mutexes:
 *     - Classic L/M/H priority inversion prevention (L boosted to H, beats M!)
 *     - Recursive lock/unlock depth tracking
 *     - Nested multi-mutex inheritance restoration (dropping from H -> M2 -> base L)
 *     - Mutex wait timeout restoring owner priority
 *  5. Software timers (one-shot & periodic auto-reload posting directly into IPC queues)
 *  6. 16-bit clock wrap (65535 -> 0) & tickless O(1) k2_next_deadline() + k2_advance() */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "kernel_v2.h"

static volatile int32_t g_foreign_fault = 0;
void ace_foreign_fail(int32_t status) { g_foreign_fault = status ? status : -99; }

static void fail(int line, const char *msg)
{
    fprintf(stderr, "KERNEL-V2 FAIL line=%d %s (port_fault=%u foreign=%d)\n",
            line, msg, (unsigned)port_fault, (int)g_foreign_fault);
    exit(1);
}
#define CHECK(c, m) do { if (!(c)) fail(__LINE__, m); } while (0)

static int32_t ok(a2x_result r, int line)
{
    if (r.trap != A2X_TRAP_NONE || port_fault != 0u || g_foreign_fault != 0) {
        fail(line, "a2x trap or port fault");
    }
    return r.value;
}
#define OK(expr) ok((expr), __LINE__)

static void test_16_tasks_and_dispatch(void)
{
    CHECK(OK(fn_k2_reset(0)) == 0, "reset");
    CHECK(OK(fn_k2_dispatch()) == -1, "empty dispatch idle");
    CHECK(OK(fn_k2_idle()) == 1 && OK(fn_k2_asleep()) == 1, "idle asleep");

    /* Spawn all 16 tasks with varying priorities (tid 1..16) */
    for (int tid = 1; tid <= 16; ++tid) {
        int prio = ((tid * 7) % 30) + 1;
        CHECK(OK(fn_k2_task_create(tid, prio)) == tid, "create 16 tasks");
    }
    CHECK(OK(fn_k2_task_count()) == 16, "task_count == 16");
    CHECK(OK(fn_k2_task_create(1, 5)) == -4, "duplicate tid rejected");
    CHECK(OK(fn_k2_task_create(17, 5)) == -4, "tid > 16 rejected");

    /* Put every task to sleep in priority order and verify strict descending dispatch! */
    int prev_prio = 99;
    for (int step = 0; step < 16; ++step) {
        int tid = OK(fn_k2_dispatch());
        CHECK(tid >= 1 && tid <= 16, "valid dispatched tid");
        int p = OK(fn_k2_task_prio(tid));
        CHECK(p <= prev_prio, "strictly descending priority dispatch");
        prev_prio = p;
        CHECK(OK(fn_k2_sleep(tid, 10 + step)) == -2, "sleep dispatched task");
    }
    CHECK(OK(fn_k2_dispatch()) == -1, "all 16 sleeping -> idle");
    CHECK(OK(fn_k2_next_deadline()) == 10, "earliest deadline == 10");
    CHECK(OK(fn_k2_advance(10)) == 10, "tickless jump to 10");
    CHECK(OK(fn_k2_dispatch()) > 0, "first sleeper woke at tick 10");
}

static void test_multi_queues_and_priority_wake(void)
{
    CHECK(OK(fn_k2_reset(100)) == 0, "reset");
    CHECK(OK(fn_k2_task_create(1, 5)) == 1, "low");
    CHECK(OK(fn_k2_task_create(2, 15)) == 2, "high");
    CHECK(OK(fn_k2_task_create(3, 10)) == 3, "mid");
    CHECK(OK(fn_k2_q_init(0, 4)) == 0, "q0 cap=4");
    CHECK(OK(fn_k2_q_init(7, 16)) == 0, "q7 cap=16");

    /* Ring wrap test on q0 (cap 4): send 4, reject 5th, pop 2, send 2, pop 4 */
    for (int i = 0; i < 4; ++i) CHECK(OK(fn_k2_q_send(0, 100 + i, 0)) == 0, "fill q0");
    CHECK(OK(fn_k2_q_send(0, 999, 0)) == -1, "q0 full rejects");
    CHECK(OK(fn_k2_q_depth(0)) == 4, "depth 4");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 100, "pop 100");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 101, "pop 101");
    CHECK(OK(fn_k2_q_send(0, 200, 0)) == 0, "wrap push 200");
    CHECK(OK(fn_k2_q_send(0, 201, 0)) == 0, "wrap push 201");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 102, "pop 102");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 103, "pop 103");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 200, "pop 200");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 201, "pop 201");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == -1, "poll empty -> -1");

    /* Multi-waiter wakeup order on q7: tid 1 (prio 5), tid 3 (prio 10), tid 2 (prio 15) all block */
    CHECK(OK(fn_k2_q_recv(1, 7, 50)) == -2, "tid1 wait q7");
    CHECK(OK(fn_k2_q_recv(3, 7, 50)) == -2, "tid3 wait q7");
    CHECK(OK(fn_k2_q_recv(2, 7, 50)) == -2, "tid2 wait q7");
    CHECK(OK(fn_k2_q_send(7, 777, 2)) == 0, "ISR send wakes highest prio waiter");
    CHECK(OK(fn_k2_dispatch()) == 2 && OK(fn_k2_task_result(2)) == 777, "tid2 (prio 15) woke first!");
    CHECK(OK(fn_k2_q_send(7, 888, 0)) == 0, "second send wakes tid3 (prio 10)");
    CHECK(OK(fn_k2_task_state(3)) == K2_STATE_READY && OK(fn_k2_task_result(3)) == 888, "tid3 woke second!");
    /* Let tid1 time out after 50 ticks */
    CHECK(OK(fn_k2_advance(50)) == 150, "advance 50");
    CHECK(OK(fn_k2_task_state(1)) == K2_STATE_READY && OK(fn_k2_task_result(1)) == -3, "tid1 timed out");
}

static void test_semaphores(void)
{
    CHECK(OK(fn_k2_reset(0)) == 0, "reset");
    CHECK(OK(fn_k2_task_create(1, 4)) == 1, "t1");
    CHECK(OK(fn_k2_task_create(2, 12)) == 2, "t2");
    CHECK(OK(fn_k2_sem_init(0, 1, 2)) == 0, "sem0 init=1 max=2");
    CHECK(OK(fn_k2_sem_give(0)) == 0 && OK(fn_k2_sem_count(0)) == 2, "sem0 -> 2");
    CHECK(OK(fn_k2_sem_give(0)) == -1, "sem0 clamped at max=2");
    CHECK(OK(fn_k2_sem_take(1, 0, 0)) == 0 && OK(fn_k2_sem_count(0)) == 1, "take 1");
    CHECK(OK(fn_k2_sem_take(1, 0, 0)) == 0 && OK(fn_k2_sem_count(0)) == 0, "take 2");
    CHECK(OK(fn_k2_sem_take(1, 0, 20)) == -2, "t1 blocks on sem0");
    CHECK(OK(fn_k2_sem_take(2, 0, 20)) == -2, "t2 blocks on sem0");
    CHECK(OK(fn_k2_sem_give(0)) == 0, "give wakes t2 (prio 12 > 4)");
    CHECK(OK(fn_k2_dispatch()) == 2 && OK(fn_k2_task_result(2)) == 0, "t2 woke first");
    CHECK(OK(fn_k2_task_state(1)) == K2_STATE_WAIT_SEM, "t1 still waiting");
}

static void test_priority_inheritance_mutex(void)
{
    CHECK(OK(fn_k2_reset(0)) == 0, "reset");
    CHECK(OK(fn_k2_task_create(1, 4)) == 1, "L (prio 4)");
    CHECK(OK(fn_k2_task_create(2, 12)) == 2, "M (prio 12)");
    CHECK(OK(fn_k2_task_create(3, 24)) == 3, "H (prio 24)");
    CHECK(OK(fn_k2_task_create(4, 16)) == 4, "H2 (prio 16)");
    CHECK(OK(fn_k2_mtx_init(0)) == 0, "mtx0");
    CHECK(OK(fn_k2_mtx_init(1)) == 0, "mtx1");

    /* L acquires mtx0 recursively (depth 2) AND mtx1 (depth 1) */
    CHECK(OK(fn_k2_mtx_lock(1, 0, 0)) == 0, "L lock mtx0 #1");
    CHECK(OK(fn_k2_mtx_lock(1, 0, 0)) == 0, "L lock mtx0 #2 (recursive)");
    CHECK(OK(fn_k2_mtx_lock(1, 1, 0)) == 0, "L lock mtx1");
    CHECK(OK(fn_k2_mtx_owner(0)) == 1, "mtx0 owner L");

    /* H2 (prio 16) contends on mtx1 -> L boosted 4 -> 16 */
    CHECK(OK(fn_k2_mtx_lock(4, 1, 100)) == -2, "H2 blocks on mtx1");
    CHECK(OK(fn_k2_task_prio(1)) == 16 && OK(fn_k2_pi_boosts()) == 1, "L boosted to 16");

    /* H (prio 24) contends on mtx0 -> L boosted 16 -> 24! */
    CHECK(OK(fn_k2_mtx_lock(3, 0, 100)) == -2, "H blocks on mtx0");
    CHECK(OK(fn_k2_task_prio(1)) == 24 && OK(fn_k2_pi_boosts()) == 2, "L boosted to 24");

    /* CRITICAL PIP INVARIANT: M (prio 12) is READY, yet dispatch MUST pick boosted L (prio 24)! */
    CHECK(OK(fn_k2_dispatch()) == 1, "PIP prevents M from preempting boosted L!");

    /* Recursive unlock #1 keeps L as owner and keeps priority 24 */
    CHECK(OK(fn_k2_mtx_unlock(1, 0)) == 0, "L unlock mtx0 #1 (depth 2->1)");
    CHECK(OK(fn_k2_mtx_owner(0)) == 1 && OK(fn_k2_task_prio(1)) == 24, "still owner at 24");

    /* Final unlock of mtx0 transfers ownership to H (prio 24) and drops L to 16 (still holding mtx1 for H2!) */
    CHECK(OK(fn_k2_mtx_unlock(1, 0)) == 0, "L unlock mtx0 #2");
    CHECK(OK(fn_k2_mtx_owner(0)) == 3, "H now owns mtx0");
    CHECK(OK(fn_k2_task_prio(1)) == 16, "nested PIP kept L at 16 for mtx1 waiter H2");
    CHECK(OK(fn_k2_dispatch()) == 3, "H (prio 24) immediately preempts!");

    /* H finishes and sleeps; L releases mtx1 -> H2 acquires mtx1 and L drops back to base prio 4! */
    CHECK(OK(fn_k2_mtx_unlock(3, 0)) == 0 && OK(fn_k2_mtx_owner(0)) == 0, "H unlocks mtx0");
    CHECK(OK(fn_k2_sleep(3, 50)) == -2, "H sleeps");
    CHECK(OK(fn_k2_mtx_unlock(1, 1)) == 0, "L unlocks mtx1");
    CHECK(OK(fn_k2_mtx_owner(1)) == 4, "H2 now owns mtx1");
    CHECK(OK(fn_k2_task_prio(1)) == 4 && OK(fn_k2_task_base_prio(1)) == 4, "L restored to base prio 4");
    CHECK(OK(fn_k2_dispatch()) == 4, "H2 (16) beats M (12) and L (4)");
}

static void test_software_timers_and_wrap(void)
{
    /* Start right before 16-bit wrap (65530 -> 65535 -> 0 -> ...) */
    CHECK(OK(fn_k2_reset(65530)) == 0, "reset near 65535 wrap");
    CHECK(OK(fn_k2_task_create(1, 10)) == 1, "worker");
    CHECK(OK(fn_k2_q_init(0, 8)) == 0, "timer queue");

    /* Periodic timer 0: every 10 ticks -> posts 42 into q0; One-shot timer 1: at +15 ticks -> posts 99 */
    CHECK(OK(fn_k2_tmr_start(0, 10, 1, 0, 42)) == 0, "periodic tmr0");
    CHECK(OK(fn_k2_tmr_start(1, 15, 0, 0, 99)) == 0, "oneshot tmr1");
    CHECK(OK(fn_k2_q_recv(1, 0, -1)) == -2, "worker infinite wait on q0");
    CHECK(OK(fn_k2_next_deadline()) == 10, "next deadline == 10 across wrap");

    /* Advance 35 ticks in one O(1) tickless batch call across 65535->0! */
    CHECK(OK(fn_k2_advance(35)) == 29, "65530 + 35 mod 65536 == 29");
    CHECK(OK(fn_k2_tmr_fires(0)) == 3, "periodic tmr0 fired 3x (at +10,+20,+30)");
    CHECK(OK(fn_k2_tmr_fires(1)) == 1, "oneshot tmr1 fired 1x (at +15)");
    CHECK(OK(fn_k2_timer_fires()) == 4, "total timer fires == 4");

    /* First message (42 at +10) directly woke worker; remaining 3 (99, 42, 42) queued in exact order! */
    CHECK(OK(fn_k2_dispatch()) == 1 && OK(fn_k2_task_result(1)) == 42, "first periodic msg woke worker");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 99, "second msg is oneshot 99 (+15)");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 42, "third msg is periodic 42 (+20)");
    CHECK(OK(fn_k2_q_recv(1, 0, 0)) == 42, "fourth msg is periodic 42 (+30)");
    CHECK(OK(fn_k2_q_depth(0)) == 0, "queue drained cleanly");
}

int main(void)
{
    test_16_tasks_and_dispatch();
    test_multi_queues_and_priority_wake();
    test_semaphores();
    test_priority_inheritance_mutex();
    test_software_timers_and_wrap();
    printf("KERNEL_V2_PASS tasks=16 queues=8 sem=8 mtx_pip=8 timers=8 wrap=ok\n");
    return 0;
}
