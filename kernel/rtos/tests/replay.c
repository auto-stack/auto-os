// Deterministic virtual clock. Single steps are the oracle for fast-forward.
#include <inttypes.h>
#include <stdio.h>
#include "clock54.h"
#include "kernel.h"

#ifdef OS126_BAD_DISPATCH
// Negative control: link with -Wl,--wrap=fn_dispatch. Preserve traps.
extern a2x_result __real_fn_dispatch(void);
a2x_result __wrap_fn_dispatch(void)
{
    a2x_result r = __real_fn_dispatch();
    if (!r.trap && r.value == 2)
        r.value = 1;
    return r;
}
#endif

#define EXPECT(call, wanted) do {                                           \
    a2x_result actual = (call);                                             \
    if (port_fault || actual.trap || actual.value != (wanted)) {                          \
        fprintf(stderr, "OS126 REPLAY FAIL %s %s expected=%d got=%d trap=%d\n", \
                scenario, #call, (int)(wanted), (int)actual.value,          \
                (int)actual.trap);                                          \
        return 1;                                                           \
    }                                                                       \
} while (0)

// Restore an identical CPU0 snapshot for both paths, including stale queue
// words and deadlines. Compare every slot, not only the final clock value.
static int compare_advance(const char *scenario, uint32_t elapsed)
{
    int32_t before[32], after[32];
    for (int i = 0; i < 32; ++i) before[i] = port_load(i, 0);
    for (uint32_t t = 1; t <= elapsed; ++t)
        EXPECT(fn_tick(), (int32_t)((before[0] + t) & 65535u));
    for (int i = 0; i < 32; ++i) after[i] = port_load(i, 0);
    for (int i = 0; i < 32; ++i) port_store(i, before[i]);
    EXPECT(fn_advance(elapsed & 65535u, elapsed >= 65536u), after[0]);
    for (int i = 0; i < 32; ++i) {
        int32_t got = port_load(i, 0);
        if (port_fault || got != after[i]) {
            fprintf(stderr, "OS126 REPLAY FAIL %s elapsed=%u slot=%d expected=%d got=%d\n",
                    scenario, (unsigned)elapsed, i, (int)after[i], (int)got);
            return 1;
        }
    }
    return 0;
}

// The host has native wide division. Compare both outputs independently.
static int check_periods(uint64_t delta)
{
    uint32_t rem = UINT32_MAX;
    uint64_t count = periods(delta, &rem);
    if (count != delta / QUANTUM || rem != delta % QUANTUM) {
        fprintf(stderr, "OS126 REPLAY FAIL clock54 delta=%" PRIu64
                " periods=%" PRIu64 " rem=%" PRIu32 "\n", delta, count, rem);
        return 1;
    }
    return 0;
}

static int compare_clock54(void)
{
    const uint64_t half = UINT64_C(1) << 53, turn = half * 2;
    const uint64_t wide = UINT64_C(1) << 32;
    // Exercise carries across each of the five base-4096 digits, the
    // batching threshold, the 32-bit quotient limit and the last whole tick.
    const uint64_t edges[] = {
        UINT64_C(1) << 12, UINT64_C(1) << 24, wide, UINT64_C(1) << 36,
        UINT64_C(1) << 48, QUANTUM, IRQ_BATCH * QUANTUM, wide * QUANTUM,
        (wide + 1) * QUANTUM, ((half - 1) / QUANTUM) * QUANTUM
    };
    if (check_periods(0) || check_periods(half - 1)) return 1;
    unsigned divisions = 2;
    for (unsigned i = 0; i < sizeof edges / sizeof edges[0]; ++i) {
        uint64_t edge = edges[i];
        if (check_periods(edge - 1) || check_periods(edge) || check_periods(edge + 1))
            return 1;
        divisions += 3;
    }
    for (unsigned seed = 1; seed <= 4; ++seed) {
        uint64_t state = seed;
        for (unsigned j = 0; j < 1024; ++j) {
            state = state * UINT64_C(6364136223846793005) + UINT64_C(1442695040888963407);
            if (check_periods(state >> 11)) return 1;
            ++divisions;
        }
    }

    // Construct times forwards from each alarm. Exactly half a turn is excluded.
    const uint64_t alarms[] = {0, 1, half - 1, half, turn - 1};
    const uint64_t steps[] = {0, 1, half - 1, half, half + 1, turn - 1};
    unsigned comparisons = 0;
    for (unsigned i = 0; i < sizeof alarms / sizeof alarms[0]; ++i) {
        for (unsigned j = 0; j < sizeof steps / sizeof steps[0]; ++j) {
            uint64_t now = (alarms[i] + steps[j]) % turn;
            int got = reached(now, alarms[i]);
            if (got != (steps[j] < half)) {
                fprintf(stderr, "OS126 REPLAY FAIL clock54 now=%" PRIu64
                        " alarm=%" PRIu64 " reached=%d\n", now, alarms[i], got);
                return 1;
            }
            ++comparisons;
        }
    }
    printf("OS126 REPLAY clock54 divmod=%u reached=%u\n", divisions, comparisons);
    return 0;
}

int main(void)
{
    const char *scenario = "priority";
    EXPECT(fn_reset(0), 0);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_sleep(2, 2), -2);
    EXPECT(fn_dispatch(), 1);
    EXPECT(fn_tick(), 1);
    EXPECT(fn_dispatch(), 1);
    EXPECT(fn_tick(), 2);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_result(2), -3);
    EXPECT(fn_wakes(2), 1);
    puts("OS126 REPLAY priority dispatch=2,1,1,2");

    scenario = "fifo";
    EXPECT(fn_reset(0), 0);
    EXPECT(fn_wait(2, 0), -1);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_send(11, 0), 0);
    EXPECT(fn_send(22, 2), 0);
    EXPECT(fn_send(33, 0), -1);
    EXPECT(fn_depth(), 2);
    EXPECT(fn_wait(2, 0), 11);
    EXPECT(fn_depth(), 1);
    EXPECT(fn_send(INT32_MAX, 0), 0);
    EXPECT(fn_wait(2, 5), 22);
    EXPECT(fn_wait(2, 0), INT32_MAX);
    EXPECT(fn_wait(2, 0), -1);
    EXPECT(fn_depth(), 0);
    EXPECT(fn_wakes(2), 0);
    puts("OS126 REPLAY fifo full=-1 pop=11,22,2147483647 empty=-1");

    // Same deadline and message. Only the order at the wrap boundary changes.
    scenario = "event_first";
    EXPECT(fn_reset(65534), 0);
    EXPECT(fn_wait(2, 2), -2);
    EXPECT(fn_tick(), 65535);
    EXPECT(fn_dispatch(), 1);
    EXPECT(fn_send(0, 2), 0);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_tick(), 0);
    EXPECT(fn_result(2), 0);
    EXPECT(fn_wakes(2), 1);
    EXPECT(fn_depth(), 0);
    puts("OS126 REPLAY event_first tick=0 result=0 wakes=1 depth=0");

    scenario = "timeout_first";
    EXPECT(fn_reset(65534), 0);
    EXPECT(fn_wait(2, 2), -2);
    EXPECT(fn_tick(), 65535);
    EXPECT(fn_dispatch(), 1);
    EXPECT(fn_tick(), 0);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_send(0, 2), 0);
    EXPECT(fn_result(2), -3);
    EXPECT(fn_wakes(2), 1);
    EXPECT(fn_depth(), 1);
    EXPECT(fn_wait(2, 0), 0);
    EXPECT(fn_depth(), 0);
    puts("OS126 REPLAY timeout_first tick=0 result=-3 wakes=1 depth=1 pop=0");

    // The low task waited first. The high task must still get the first value.
    scenario = "receivers";
    EXPECT(fn_reset(0), 0);
    EXPECT(fn_wait(1, 1), -2);
    EXPECT(fn_wait(2, 1), -2);
    EXPECT(fn_dispatch(), -1);
    EXPECT(fn_send(41, 2), 0);
    EXPECT(fn_result(2), 41);
    EXPECT(fn_result(1), -2);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_send(42, 0), 0);
    EXPECT(fn_tick(), 1);
    EXPECT(fn_result(1), 42);
    EXPECT(fn_result(2), 41);
    EXPECT(fn_wakes(1), 1);
    EXPECT(fn_wakes(2), 1);
    EXPECT(fn_depth(), 0);
    puts("OS126 REPLAY receivers high=41 low=42 wakes=1,1");

    // Neither timer-only sleeper may consume a message.
    scenario = "timer";
    EXPECT(fn_reset(65535), 0);
    EXPECT(fn_sleep(2, 2), -2);
    EXPECT(fn_sleep(1, 2), -2);
    EXPECT(fn_idle(), 1);
    EXPECT(fn_asleep(), 1);
    EXPECT(fn_send(17, 2), 0);
    EXPECT(fn_tick(), 0);
    EXPECT(fn_dispatch(), -1);
    EXPECT(fn_asleep(), 1);
    EXPECT(fn_tick(), 1);
    EXPECT(fn_asleep(), 0);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_wakes(1), 1);
    EXPECT(fn_wakes(2), 1);
    EXPECT(fn_wait(2, 0), 17);
    puts("OS126 REPLAY timer asleep=1,1,0 dispatch=2 pop=17");

    // Inject before idle, then again after entry, checking cancellation both ways.
    scenario = "cancel";
    EXPECT(fn_reset(0), 0);
    EXPECT(fn_wait(2, 2), -2);
    EXPECT(fn_sleep(1, 3), -2);
    EXPECT(fn_send(71, 2), 0);
    EXPECT(fn_idle(), 0);
    EXPECT(fn_asleep(), 0);
    EXPECT(fn_result(2), 71);
    EXPECT(fn_wait(2, 2), -2);
    EXPECT(fn_idle(), 1);
    EXPECT(fn_asleep(), 1);
    EXPECT(fn_send(72, 2), 0);
    EXPECT(fn_asleep(), 0);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_tick(), 1);
    EXPECT(fn_tick(), 2);
    EXPECT(fn_result(2), 72);
    EXPECT(fn_wakes(2), 2);
    EXPECT(fn_wakes(1), 0);
    puts("OS126 REPLAY cancel asleep=0,1,0 result=71,72 wakes=2");

    scenario = "invalid";
    EXPECT(fn_reset(65535), 0);
    EXPECT(fn_wait(0, 0), -4);
    EXPECT(fn_sleep(3, 1), -4);
    EXPECT(fn_wait(2, -1), -4);
    EXPECT(fn_sleep(2, 32768), -4);
    EXPECT(fn_dispatch(), 2);
    EXPECT(fn_wait(2, 32767), -2);
    EXPECT(fn_send(-1, 0), -4);
    EXPECT(fn_send(88, 1), -4);
    EXPECT(fn_send(88, 3), -4);
    EXPECT(fn_tick(), 0);
    EXPECT(fn_dispatch(), 1);
    EXPECT(fn_depth(), 0);
    EXPECT(fn_wakes(2), 0);
    EXPECT(fn_result(2), -2);
    EXPECT(fn_send(88, 2), 0);
    EXPECT(fn_result(2), 88);
    EXPECT(fn_wakes(2), 1);
    puts("OS126 REPLAY invalid rejected=7 valid=88 wakes=1");

    scenario = "advance";
    const uint32_t spans[] = {0, 1, 63, 64, 65, 66, 127, 128, 129, 32767,
                              65535, 65536, 65537, 131073};
    const int delays[][2] = {{1, 65}, {32767, 64}, {65, 65}};
    unsigned comparisons = 0;
    for (unsigned d = 0; d < sizeof delays / sizeof delays[0]; ++d) {
        for (unsigned j = 0; j < sizeof spans / sizeof spans[0]; ++j) {
            EXPECT(fn_reset(65534), 0);
            EXPECT(fn_sleep(1, delays[d][0]), -2);
            EXPECT(fn_wait(2, delays[d][1]), -2);
            EXPECT(fn_idle(), 1);
            if (compare_advance(scenario, spans[j])) return 1;
            ++comparisons;
        }
    }
    printf("OS126 REPLAY advance comparisons=%u slots=32\n", comparisons);

    // Process a task send at its timestamp before accounting for the rest
    // of the masked interval. At the exact deadline the timeout wins.
    scenario = "advance_send";
    for (uint32_t at = 64; at <= 66; ++at) {
        EXPECT(fn_reset(65534), 0);
        EXPECT(fn_wait(2, 65), -2);
        if (compare_advance(scenario, at)) return 1;
        EXPECT(fn_send(41, 0), 0);
        if (compare_advance(scenario, 131 - at)) return 1;
        EXPECT(fn_result(2), at == 64 ? 41 : -3);
        EXPECT(fn_depth(), at == 64 ? 0 : 1);
        EXPECT(fn_wakes(2), 1);
        EXPECT(fn_dispatch(), 2);
        if (at != 64) EXPECT(fn_wait(2, 0), 41);
        EXPECT(fn_wait(2, 0), -1);
        EXPECT(fn_tick(), 130);
        EXPECT(fn_wakes(2), 1);
    }
    puts("OS126 REPLAY advance_send at=64,65,66 result=41,-3,-3 wakes=1");

    scenario = "advance_invalid";
    EXPECT(fn_reset(65535), 0);
    EXPECT(fn_wait(2, 1), -2);
    EXPECT(fn_advance(-1, 0), -4);
    EXPECT(fn_advance(65536, 1), -4);
    EXPECT(fn_advance(1, -1), -4);
    EXPECT(fn_advance(1, 2), -4);
    EXPECT(fn_result(2), -2);
    EXPECT(fn_wakes(2), 0);
    EXPECT(fn_tick(), 0);
    EXPECT(fn_result(2), -3);
    EXPECT(fn_wakes(2), 1);
    puts("OS126 REPLAY advance_invalid rejected=4 tick=0 wakes=1");
    return compare_clock54();
}
