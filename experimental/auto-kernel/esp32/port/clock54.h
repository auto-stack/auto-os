#pragma once
#include <stdint.h>

#define MASK54 ((UINT64_C(1) << 54) - 1)
#define HALF54 (UINT64_C(1) << 53)
#define QUANTUM 240000u
#define IRQ_BATCH 64u

/* A snapshot must be taken less than half a hardware revolution after
 * the previous settled grid point. Measure both counts modulo 2^54. */
static inline int reached(uint64_t now, uint64_t alarm)
{
    return ((now - alarm) & MASK54) < HALF54;
}

/* Exact divmod without a compiler runtime or a loop proportional to the
 * elapsed time. Each base-4096 digit fits in 32 bits including the carry. */
static inline uint64_t periods(uint64_t elapsed, uint32_t *fraction)
{
    _Static_assert(QUANTUM <= (1u << 20), "radix overflow");
    uint64_t quotient = 0;
    uint32_t rem = 0;
    for (unsigned digit = 0; digit < 5; ++digit) {
        uint32_t value = (rem << 12) | ((elapsed >> 48) & 4095u);
        quotient = (quotient << 12) | (value / QUANTUM);
        rem = value % QUANTUM;
        elapsed <<= 12;
    }
    *fraction = rem;
    return quotient;
}
