/* AutoKernel Core: Monotonic Time & Wrap-Safe Deadline Arithmetic.
 *
 * Unifies:
 *  - 54-bit hardware counter wrap & exact base-4096 division (from ESP32 TG0 clock54.h,
 *    zero compiler runtime __udivdi3 dependency for bare-metal RV32/Xtensa)
 *  - 16-bit logical tick wrap (compatible with kernel_v2.at 0..65535 clock)
 *  - 64-bit monotonic nanoseconds (ak_ns_t, shared with MMU Framekernel & tickless sleep) */
#ifndef AUTOKERNEL_AK_TIME_H
#define AUTOKERNEL_AK_TIME_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef uint64_t ak_ns_t;

#define AK_DEADLINE_NONE UINT64_MAX

/* ---------- 54-bit Hardware Counter Wrap Math (zero __udivdi3) ---------- */

#define AK_CLOCK54_MASK  ((UINT64_C(1) << 54) - 1u)
#define AK_CLOCK54_HALF  (UINT64_C(1) << 53)

static inline int ak_clock54_reached(uint64_t now, uint64_t target)
{
    return ((now - target) & AK_CLOCK54_MASK) < AK_CLOCK54_HALF;
}

static inline uint64_t ak_clock54_elapsed(uint64_t now, uint64_t start)
{
    return (now - start) & AK_CLOCK54_MASK;
}

/* Exact quotient/remainder for elapsed / quantum without 64-bit division runtime.
 * Requires quantum > 0 and quantum <= (1 << 20). */
static inline uint64_t ak_clock54_periods(uint64_t elapsed, uint32_t quantum, uint32_t *remainder)
{
    uint64_t q = 0u;
    uint32_t r = 0u;
    for (int shift = 48; shift >= 0; shift -= 12) {
        uint32_t chunk = (r << 12) | (uint32_t)((elapsed >> shift) & 0xfffu);
        uint32_t digit = chunk / quantum;
        r = chunk - digit * quantum;
        q = (q << 12) | digit;
    }
    if (remainder) {
        *remainder = r;
    }
    return q;
}

/* ---------- 16-bit Logical Tick Wrap Math (kernel_v2.at compatible) ---------- */

static inline bool ak_tick16_reached(uint16_t now, uint16_t deadline)
{
    return (uint16_t)(now - deadline) < 32768u;
}

static inline uint16_t ak_tick16_remaining(uint16_t now, uint16_t deadline)
{
    uint16_t diff = (uint16_t)(deadline - now);
    return (diff < 32768u) ? diff : 0u;
}

/* ---------- 64-bit Monotonic Nanosecond Math (MCU tickless + MMU) ---------- */

static inline bool ak_ns_reached(ak_ns_t now, ak_ns_t deadline)
{
    if (deadline == AK_DEADLINE_NONE) {
        return false;
    }
    return (uint64_t)(now - deadline) < (UINT64_C(1) << 63);
}

static inline ak_ns_t ak_ns_remaining(ak_ns_t now, ak_ns_t deadline)
{
    if (deadline == AK_DEADLINE_NONE) {
        return AK_DEADLINE_NONE;
    }
    if (ak_ns_reached(now, deadline)) {
        return 0u;
    }
    return deadline - now;
}

static inline ak_ns_t ak_deadline_min(ak_ns_t a, ak_ns_t b)
{
    return (a < b) ? a : b;
}

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_AK_TIME_H */
