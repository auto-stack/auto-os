/* AutoKernel RTOS <-> Core Compatibility Shim (`clock54.h`).
 * Delegates 54-bit hardware counter wrap math directly to `kernel/core/include/autokernel/ak_time.h`
 * so MCU RTOS and MMU Framekernel share a single verified monotonic time implementation. */
#pragma once
#include "autokernel/ak_time.h"

#define MASK54  AK_CLOCK54_MASK
#define HALF54  AK_CLOCK54_HALF

static inline int reached(uint64_t now, uint64_t target)
{
    return ak_clock54_reached(now, target);
}

static inline uint64_t periods(uint64_t elapsed, uint32_t *remainder)
{
    return ak_clock54_periods(elapsed, QUANTUM, remainder);
}
