#pragma once
#include <stdint.h>
/* a2c emits these MSVC intrinsics even in unused static inline helpers.
 * Declarations only. Any use by this i32 profile must fail at link time. */
int64_t _mul128(int64_t, int64_t, int64_t *);
uint64_t _umul128(uint64_t, uint64_t, uint64_t *);
