#pragma once
#include <stdint.h>
#include "a2x_c_runtime.h"
#include "observe.h"

// Private scalar ABI of ../core/kernel.at. Caller serializes transitions.
a2x_result fn_reset(int32_t now);
a2x_result fn_dispatch(void);
a2x_result fn_wait(int32_t id, int32_t ticks);
a2x_result fn_sleep(int32_t id, int32_t ticks);
a2x_result fn_tick(void);
// delta = elapsed ticks modulo 65536, whole = elapsed ticks >= 65536.
a2x_result fn_advance(int32_t delta, int32_t whole);
a2x_result fn_result(int32_t id);
a2x_result fn_send(int32_t value, int32_t level);
a2x_result fn_depth(void);
a2x_result fn_wakes(int32_t id);
a2x_result fn_wake_tick(int32_t id);
a2x_result fn_idle(void);
a2x_result fn_asleep(void);
