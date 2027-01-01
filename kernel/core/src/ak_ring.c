/* AutoKernel Core: Zero-Heap Bounded Completion & Submission Ring Implementation. */
#include "autokernel/ak_ring.h"

static bool ak_is_pow2(uint32_t v)
{
    return v >= 2u && (v & (v - 1u)) == 0u;
}

ak_status_t ak_cring_init(ak_cring_t *ring, ak_cqe_t *storage, uint32_t capacity)
{
    if (!ring || !storage || !ak_is_pow2(capacity)) {
        return AK_EINVAL;
    }
    ring->entries = storage;
    ring->mask = capacity - 1u;
    ring->head = 0u;
    ring->tail = 0u;
    ring->dropped = 0u;
    return AK_OK;
}

uint32_t ak_cring_len(const ak_cring_t *ring)
{
    if (!ring || !ring->entries) {
        return 0u;
    }
    return (uint32_t)(ring->tail - ring->head);
}

uint32_t ak_cring_cap(const ak_cring_t *ring)
{
    if (!ring || !ring->entries) {
        return 0u;
    }
    return ring->mask + 1u;
}

bool ak_cring_is_empty(const ak_cring_t *ring)
{
    return ak_cring_len(ring) == 0u;
}

bool ak_cring_is_full(const ak_cring_t *ring)
{
    if (!ring || !ring->entries) {
        return true;
    }
    return ak_cring_len(ring) >= (ring->mask + 1u);
}

ak_status_t ak_cring_push(ak_cring_t *ring, const ak_cqe_t *cqe)
{
    if (!ring || !ring->entries || !cqe) {
        return AK_EINVAL;
    }
    if (ak_cring_is_full(ring)) {
        ring->dropped += 1u;
        return AK_EFULL;
    }
    ring->entries[ring->tail & ring->mask] = *cqe;
    ring->tail += 1u;
    return AK_OK;
}

ak_status_t ak_cring_pop(ak_cring_t *ring, ak_cqe_t *out)
{
    if (!ring || !ring->entries || !out) {
        return AK_EINVAL;
    }
    if (ak_cring_is_empty(ring)) {
        return AK_EAGAIN;
    }
    *out = ring->entries[ring->head & ring->mask];
    ring->head += 1u;
    return AK_OK;
}

ak_status_t ak_sring_init(ak_sring_t *ring, ak_sqe_t *storage, uint32_t capacity)
{
    if (!ring || !storage || !ak_is_pow2(capacity)) {
        return AK_EINVAL;
    }
    ring->entries = storage;
    ring->mask = capacity - 1u;
    ring->head = 0u;
    ring->tail = 0u;
    ring->dropped = 0u;
    return AK_OK;
}

uint32_t ak_sring_len(const ak_sring_t *ring)
{
    if (!ring || !ring->entries) {
        return 0u;
    }
    return (uint32_t)(ring->tail - ring->head);
}

ak_status_t ak_sring_push(ak_sring_t *ring, const ak_sqe_t *sqe)
{
    if (!ring || !ring->entries || !sqe) {
        return AK_EINVAL;
    }
    if (ak_sring_len(ring) >= (ring->mask + 1u)) {
        ring->dropped += 1u;
        return AK_EFULL;
    }
    ring->entries[ring->tail & ring->mask] = *sqe;
    ring->tail += 1u;
    return AK_OK;
}

ak_status_t ak_sring_pop(ak_sring_t *ring, ak_sqe_t *out)
{
    if (!ring || !ring->entries || !out) {
        return AK_EINVAL;
    }
    if (ak_sring_len(ring) == 0u) {
        return AK_EAGAIN;
    }
    *out = ring->entries[ring->head & ring->mask];
    ring->head += 1u;
    return AK_OK;
}
