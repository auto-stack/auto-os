/* ARMv8-A 39-bit VA (4 KiB granule) Dynamic Per-Domain Page Tables & Frame Reclamation. */
#ifndef AUTOKERNEL_MMU_PGTABLE_H
#define AUTOKERNEL_MMU_PGTABLE_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "autokernel/ak_types.h"

#define AK_PAGE_SIZE 4096ULL

/* User virtual address conventions for loaded ELF64 domains */
#define AK_USER_STACK_VA      0x10001000ULL /* 4 KiB: main EL0 stack (RW+NX) */
#define AK_USER_UPCALL_STK_VA 0x10003000ULL /* 4 KiB: dedicated EL0 Upcall stack (RW+NX) */
#define AK_USER_DATA_VA       0x10002000ULL /* 4 KiB: domain-private data page (RW+NX) */
#define AK_USER_SECRET_VA     0x20000000ULL /* 4 KiB: mapped ONLY in Domain 1, UNMAPPED in Domain 2! */

/* Page permission flags (W^X enforced: WRITE + EXEC simultaneously is rejected!) */
enum {
    AK_MAP_READ  = (1u << 0),
    AK_MAP_WRITE = (1u << 1),
    AK_MAP_EXEC  = (1u << 2)
};

typedef struct {
    uint64_t l1_pa; /* Dynamically allocated 4 KiB L1 root table */
} ak_pagetable_t;

ak_status_t mmu_create_domain_table(ak_pagetable_t *pt);
ak_status_t mmu_clone_cow_table(ak_pagetable_t *src, ak_pagetable_t *dst);
ak_status_t mmu_handle_cow_fault(ak_pagetable_t *pt, uint64_t fault_va);
ak_status_t mmu_map_user_page(ak_pagetable_t *pt, uint64_t va, uint64_t pa, uint32_t perm);
ak_status_t mmu_unmap_user_page(ak_pagetable_t *pt, uint64_t va);
uint64_t    mmu_va_to_pa_kernel(const ak_pagetable_t *pt, uint64_t va);
void        mmu_destroy_domain_table(ak_pagetable_t *pt);

extern volatile uint64_t g_cow_faults_resolved;

void mmu_enable_kernel_base(void);
void mmu_enable_kernel_base_secondary(void);
void mmu_switch_domain(const ak_pagetable_t *pt, uint16_t asid);
void mmu_switch_to_kernel_base(void);
void mmu_flush_icache_all(void);

#endif /* AUTOKERNEL_MMU_PGTABLE_H */
