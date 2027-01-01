/* AutoKernel MMU: SMP-Safe Bitmap 4 KiB Physical Frame Allocator (freestanding C11). */
#include "palloc.h"
#include "smp.h"

#define MAX_FRAMES 16384u /* 64 MiB max tracked pool */

static uint64_t g_pool_base = 0ULL;
static uint64_t g_total_frames = 0ULL;
static uint64_t g_used_frames = 0ULL;
static uint64_t g_bitmap[MAX_FRAMES / 64u];
static uint16_t g_frame_ref[MAX_FRAMES];
static ak_spinlock_t g_palloc_lock = { 0u };

static void zero_4k(uint64_t pa)
{
    uint64_t *p = (uint64_t *)(uintptr_t)pa;
    for (size_t i = 0; i < 512; ++i) {
        p[i] = 0ULL;
    }
}

void palloc_init(uint64_t pool_start_pa, uint64_t pool_end_pa)
{
    uint64_t start = (pool_start_pa + AK_PALLOC_PAGE_SIZE - 1ULL) & ~(AK_PALLOC_PAGE_SIZE - 1ULL);
    uint64_t end = pool_end_pa & ~(AK_PALLOC_PAGE_SIZE - 1ULL);
    g_pool_base = start;
    g_used_frames = 0ULL;
    for (size_t i = 0; i < (MAX_FRAMES / 64u); ++i) {
        g_bitmap[i] = 0ULL;
    }
    for (size_t i = 0; i < MAX_FRAMES; ++i) {
        g_frame_ref[i] = 0u;
    }
    if (end <= start) {
        g_total_frames = 0ULL;
        return;
    }
    uint64_t count = (end - start) / AK_PALLOC_PAGE_SIZE;
    if (count > MAX_FRAMES) {
        count = MAX_FRAMES;
    }
    g_total_frames = count;
}

uint64_t palloc_alloc_page(void)
{
    ak_spin_lock(&g_palloc_lock);
    uint64_t words = (g_total_frames + 63u) / 64u;
    uint64_t pa = 0ULL;
    for (uint64_t w = 0; w < words && !pa; ++w) {
        if (g_bitmap[w] != ~0ULL) {
            for (uint64_t bit = 0; bit < 64u; ++bit) {
                uint64_t idx = w * 64u + bit;
                if (idx >= g_total_frames) {
                    break;
                }
                if ((g_bitmap[w] & (1ULL << bit)) == 0ULL) {
                    g_bitmap[w] |= (1ULL << bit);
                    g_frame_ref[idx] = 1u;
                    g_used_frames += 1ULL;
                    pa = g_pool_base + idx * AK_PALLOC_PAGE_SIZE;
                    break;
                }
            }
        }
    }
    ak_spin_unlock(&g_palloc_lock);
    if (pa) {
        zero_4k(pa);
    }
    return pa;
}

void palloc_retain_page(uint64_t pa)
{
    if (pa < g_pool_base || (pa & (AK_PALLOC_PAGE_SIZE - 1ULL)) != 0ULL) {
        return;
    }
    uint64_t idx = (pa - g_pool_base) / AK_PALLOC_PAGE_SIZE;
    if (idx >= g_total_frames) {
        return;
    }
    ak_spin_lock(&g_palloc_lock);
    if (g_frame_ref[idx] > 0u && g_frame_ref[idx] < 0xffffu) {
        g_frame_ref[idx] += 1u;
    }
    ak_spin_unlock(&g_palloc_lock);
}

uint16_t palloc_page_refcount(uint64_t pa)
{
    if (pa < g_pool_base || (pa & (AK_PALLOC_PAGE_SIZE - 1ULL)) != 0ULL) {
        return 0u;
    }
    uint64_t idx = (pa - g_pool_base) / AK_PALLOC_PAGE_SIZE;
    if (idx >= g_total_frames) {
        return 0u;
    }
    ak_spin_lock(&g_palloc_lock);
    uint16_t r = g_frame_ref[idx];
    ak_spin_unlock(&g_palloc_lock);
    return r;
}

void palloc_free_page(uint64_t pa)
{
    if (pa < g_pool_base || (pa & (AK_PALLOC_PAGE_SIZE - 1ULL)) != 0ULL) {
        return;
    }
    uint64_t idx = (pa - g_pool_base) / AK_PALLOC_PAGE_SIZE;
    if (idx >= g_total_frames) {
        return;
    }
    uint64_t w = idx / 64u;
    uint64_t bit = idx % 64u;
    ak_spin_lock(&g_palloc_lock);
    if ((g_bitmap[w] & (1ULL << bit)) != 0ULL && g_frame_ref[idx] > 0u) {
        g_frame_ref[idx] -= 1u;
        if (g_frame_ref[idx] == 0u) {
            g_bitmap[w] &= ~(1ULL << bit);
            g_used_frames -= 1ULL;
        }
    }
    ak_spin_unlock(&g_palloc_lock);
}

uint64_t palloc_total_pages(void)
{
    return g_total_frames;
}

uint64_t palloc_used_pages(void)
{
    ak_spin_lock(&g_palloc_lock);
    uint64_t u = g_used_frames;
    ak_spin_unlock(&g_palloc_lock);
    return u;
}

/* Required by GCC freestanding C11 for large struct copy/zero lowering. */
void *memcpy(void *dst, const void *src, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0; i < n; ++i) {
        d[i] = s[i];
    }
    return dst;
}

void *memset(void *dst, int c, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    for (size_t i = 0; i < n; ++i) {
        d[i] = (uint8_t)c;
    }
    return dst;
}
