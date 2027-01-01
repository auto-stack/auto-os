/* AutoKernel MMU: Bitmap 4 KiB Physical Frame Allocator with Exact Leak Accounting. */
#ifndef AUTOKERNEL_MMU_PALLOC_H
#define AUTOKERNEL_MMU_PALLOC_H

#include <stdint.h>
#include <stddef.h>

#define AK_PALLOC_PAGE_SIZE 4096ULL

void     palloc_init(uint64_t pool_start_pa, uint64_t pool_end_pa);
uint64_t palloc_alloc_page(void);   /* Returns zeroed 4 KiB-aligned PA (ref=1), or 0 if OOM */
void     palloc_retain_page(uint64_t pa); /* Increment CoW refcount */
uint16_t palloc_page_refcount(uint64_t pa);
void     palloc_free_page(uint64_t pa);   /* Decrement refcount; frees to bitmap at 0 */
uint64_t palloc_total_pages(void);
uint64_t palloc_used_pages(void);

#endif /* AUTOKERNEL_MMU_PALLOC_H */
