/* AutoKernel MMU: Bitmap 4 KiB Physical Frame Allocator (freestanding C11). */
#include "palloc.h"

#define MAX_FRAMES 16384u /* 64 MiB max tracked pool */

static uint64_t g_pool_base = 0ULL;
static uint64_t g_total_frames = 0ULL;
static uint64_t g_used_frames = 0ULL;
static uint64_t g_bitmap[MAX_FRAMES / 64u];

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
    uint64_t words = (g_total_frames + 63u) / 64u;
    for (uint64_t w = 0; w < words; ++w) {
        if (g_bitmap[w] != ~0ULL) {
            for (uint64_t bit = 0; bit < 64u; ++bit) {
                uint64_t idx = w * 64u + bit;
                if (idx >= g_total_frames) {
                    return 0ULL;
                }
                if ((g_bitmap[w] & (1ULL << bit)) == 0ULL) {
                    g_bitmap[w] |= (1ULL << bit);
                    g_used_frames += 1ULL;
                    uint64_t pa = g_pool_base + idx * AK_PALLOC_PAGE_SIZE;
                    zero_4k(pa);
                    return pa;
                }
            }
        }
    }
    return 0ULL;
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
    if ((g_bitmap[w] & (1ULL << bit)) != 0ULL) {
        g_bitmap[w] &= ~(1ULL << bit);
        g_used_frames -= 1ULL;
    }
}

uint64_t palloc_total_pages(void)
{
    return g_total_frames;
}

uint64_t palloc_used_pages(void)
{
    return g_used_frames;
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
