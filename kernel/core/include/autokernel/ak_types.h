/* AutoKernel Core: Unified Types, Status Codes, and Capability Handles.
 *
 * Strictly freestanding C11 (zero libc / zero heap). Binary layout is mirrored
 * 1:1 by Rust `kernel/mmu/crates/autokernel-core-abi` and compatible with
 * AutoOS v2 MCU RTOS (`kernel/rtos/core/kernel_v2.at`). */
#ifndef AUTOKERNEL_AK_TYPES_H
#define AUTOKERNEL_AK_TYPES_H

#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Unified kernel status codes.
 * Values 0 .. -4 are intentionally identical to kernel_v2.at return codes
 * so MCU RTOS and MMU syscalls share one error taxonomy without translation. */
typedef enum {
    AK_OK        =  0,
    AK_EAGAIN    = -1, /* Queue empty / full / non-blocking would retry */
    AK_EWAIT     = -2, /* Caller transitioned to waiting / blocked state */
    AK_ETIMEDOUT = -3, /* Blocking wait expired before event arrived */
    AK_EINVAL    = -4, /* Invalid argument, ID, or out-of-range slot */
    AK_EPERM     = -5, /* Capability right or policy hook denied operation */
    AK_ENOMEM    = -6, /* Static pool exhausted or MMU memory limit reached */
    AK_EFULL     = -7, /* Bounded ring/queue at capacity */
    AK_EBUSY     = -8, /* Resource currently owned or contended */
    AK_EFAULT    = -9, /* Backing store fault, trap, or invalid user address */
    AK_EREVOKED  = -10 /* Capability generation mismatch (stale/revoked handle) */
} ak_status_t;

/* Kernel object kinds shared between MCU static tables and MMU capability spaces. */
typedef enum {
    AK_OBJ_NONE   = 0,
    AK_OBJ_TASK   = 1,
    AK_OBJ_QUEUE  = 2,
    AK_OBJ_RING   = 3, /* Completion/Submission ring (multi-source wait) */
    AK_OBJ_SEM    = 4,
    AK_OBJ_MUTEX  = 5,
    AK_OBJ_TIMER  = 6,
    AK_OBJ_VMO    = 7, /* MMU virtual memory object / MCU static DMA region */
    AK_OBJ_DOMAIN = 8, /* Protection domain (MCU PMP/MPU or MMU address space) */
    AK_OBJ_IRQ    = 9,
    AK_OBJ_HOOK   = 10 /* Kernel-Auto programmable policy hook */
} ak_obj_kind_t;

/* Capability rights bitmask (16-bit). */
enum {
    AK_RIGHT_NONE     = 0u,
    AK_RIGHT_READ     = (1u << 0),
    AK_RIGHT_WRITE    = (1u << 1),
    AK_RIGHT_WAIT     = (1u << 2),
    AK_RIGHT_SIGNAL   = (1u << 3),
    AK_RIGHT_MAP      = (1u << 4),
    AK_RIGHT_GRANT    = (1u << 5),
    AK_RIGHT_CONTROL  = (1u << 6),
    AK_RIGHT_IRQ      = (1u << 7),
    AK_RIGHT_ALL      = 0x00ffu
};

/* 64-bit compact Capability Handle (8 bytes, value-passed, zero heap).
 * Prevents ABA / stale integer-ID reuse across both MCU static pools and MMU CSpaces. */
typedef struct {
    uint16_t slot;   /* Index into kernel object table (0..65535) */
    uint16_t gen;    /* Monotonic generation counter (0 = invalid/null handle) */
    uint8_t  kind;   /* ak_obj_kind_t */
    uint8_t  domain; /* Protection domain / core ID (0 = kernel/local) */
    uint16_t rights; /* AK_RIGHT_* bitmask */
} ak_cap_t;

_Static_assert(sizeof(ak_cap_t) == 8, "ak_cap_t must be 8 bytes");

#define AK_CAP_NULL ((ak_cap_t){ 0u, 0u, (uint8_t)AK_OBJ_NONE, 0u, 0u })

static inline bool ak_cap_is_valid(ak_cap_t cap)
{
    return cap.gen != 0u && cap.kind != (uint8_t)AK_OBJ_NONE;
}

static inline bool ak_cap_has_rights(ak_cap_t cap, uint16_t required)
{
    return ak_cap_is_valid(cap) && ((cap.rights & required) == required);
}

static inline ak_cap_t ak_cap_make(uint16_t slot, uint16_t gen, ak_obj_kind_t kind,
                                   uint8_t domain, uint16_t rights)
{
    ak_cap_t c = { slot, gen, (uint8_t)kind, domain, rights };
    return c;
}

static inline ak_cap_t ak_cap_derive(ak_cap_t parent, uint16_t rights_mask)
{
    if (!ak_cap_has_rights(parent, AK_RIGHT_GRANT)) {
        return AK_CAP_NULL;
    }
    ak_cap_t child = parent;
    child.rights = (uint16_t)(parent.rights & rights_mask);
    return child;
}

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_AK_TYPES_H */
