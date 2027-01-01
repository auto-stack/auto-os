/* AutoKernel Core: Bounded Submission/Completion Ring (io_uring-inspired).
 *
 * Unifies:
 *  - MCU multi-source event waiting (replaces single-object wait & polling glue)
 *  - Cross-core MCU <-> SoC / ESP32-P4 <-> ESP32-C6 async command/completion rings
 *  - MMU user-space green-thread Upcall & batched async syscall completion */
#ifndef AUTOKERNEL_AK_RING_H
#define AUTOKERNEL_AK_RING_H

#include "ak_types.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Unified Submission Queue Entry (32 bytes, cache-friendly, no pointers required). */
typedef struct {
    uint16_t opcode;     /* Operation code (IPC_SEND, TIMER_ARM, IO_READ, WIFI_CMD, ...) */
    uint16_t flags;      /* Submission flags */
    uint32_t user_tag;   /* Caller correlation tag echoed into CQE */
    ak_cap_t target;     /* Target capability handle */
    uint64_t arg0;       /* Inline payload or offset / deadline */
    uint64_t arg1;       /* Inline payload or length / buffer handle */
} ak_sqe_t;

/* Unified Completion Queue Entry (32 bytes). */
typedef struct {
    uint32_t user_tag;   /* Echoed tag from SQE or source registration */
    int32_t  status;     /* ak_status_t or non-negative result count */
    uint16_t source_kind;/* ak_obj_kind_t of event source */
    uint16_t flags;      /* Completion flags (MORE, TIMEDOUT, CANCELLED, ISR) */
    uint32_t source_id;  /* Source slot / IRQ / queue ID */
    uint64_t value0;     /* Primary payload (e.g., packed message or bytes transferred) */
    uint64_t value1;     /* Secondary payload (e.g., timestamp or secondary arg) */
} ak_cqe_t;

_Static_assert(sizeof(ak_sqe_t) == 32, "ak_sqe_t must be 32 bytes");
_Static_assert(sizeof(ak_cqe_t) == 32, "ak_cqe_t must be 32 bytes");

enum {
    AK_CQE_FLAG_NONE     = 0u,
    AK_CQE_FLAG_FROM_ISR = (1u << 0),
    AK_CQE_FLAG_TIMEDOUT = (1u << 1),
    AK_CQE_FLAG_OVERFLOW = (1u << 2),
    AK_CQE_FLAG_MORE     = (1u << 3)
};

/* Zero-heap bounded Completion Ring operating over caller-provided power-of-2 storage. */
typedef struct {
    ak_cqe_t *entries;
    uint32_t  mask;      /* capacity - 1 (capacity must be power of 2) */
    uint32_t  head;      /* consumer monotonic cursor */
    uint32_t  tail;      /* producer monotonic cursor */
    uint32_t  dropped;   /* overflow drop counter */
} ak_cring_t;

/* Zero-heap bounded Submission Ring operating over caller-provided power-of-2 storage. */
typedef struct {
    ak_sqe_t *entries;
    uint32_t  mask;
    uint32_t  head;
    uint32_t  tail;
    uint32_t  dropped;
} ak_sring_t;

ak_status_t ak_cring_init(ak_cring_t *ring, ak_cqe_t *storage, uint32_t capacity);
uint32_t    ak_cring_len(const ak_cring_t *ring);
uint32_t    ak_cring_cap(const ak_cring_t *ring);
bool        ak_cring_is_empty(const ak_cring_t *ring);
bool        ak_cring_is_full(const ak_cring_t *ring);
ak_status_t ak_cring_push(ak_cring_t *ring, const ak_cqe_t *cqe);
ak_status_t ak_cring_pop(ak_cring_t *ring, ak_cqe_t *out);

ak_status_t ak_sring_init(ak_sring_t *ring, ak_sqe_t *storage, uint32_t capacity);
uint32_t    ak_sring_len(const ak_sring_t *ring);
ak_status_t ak_sring_push(ak_sring_t *ring, const ak_sqe_t *sqe);
ak_status_t ak_sring_pop(ak_sring_t *ring, ak_sqe_t *out);

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_AK_RING_H */
