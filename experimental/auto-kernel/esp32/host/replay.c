// Deterministic semantic replay. Only fn_tick advances the guest clock.
#include <stdio.h>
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
    return 0;
}
