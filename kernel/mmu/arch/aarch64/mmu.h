/* ARMv8-A 39-bit VA (4 KiB granule) Per-Domain Page Tables & Hardware Isolation. */
#ifndef AUTOKERNEL_MMU_PGTABLE_H
#define AUTOKERNEL_MMU_PGTABLE_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#define AK_PAGE_SIZE 4096ULL

/* User virtual address layout (identical VA across domains, isolated physical frames!) */
#define AK_USER_CODE_VA   0x10000000ULL /* 4 KiB: EL0 RO+X, PXN=1 (hardware W^X) */
#define AK_USER_STACK_VA  0x10001000ULL /* 4 KiB: EL0 RW+NX, PXN=1 */
#define AK_USER_DATA_VA   0x10002000ULL /* 4 KiB: EL0 RW+NX, PXN=1 (private per domain) */
#define AK_USER_SECRET_VA 0x20000000ULL /* 4 KiB: mapped ONLY in Domain 1, UNMAPPED in Domain 2! */

typedef struct {
    uint64_t l1[512] __attribute__((aligned(4096)));
    uint64_t l2_low[512] __attribute__((aligned(4096)));    /* 0x0000_0000..0x3FFF_FFFF */
    uint64_t l3_user[512] __attribute__((aligned(4096)));   /* 0x1000_0000..0x101F_FFFF */
    uint64_t l3_secret[512] __attribute__((aligned(4096))); /* 0x2000_0000..0x201F_FFFF */
} ak_pagetable_t;

void mmu_init_domain_table(ak_pagetable_t *pt,
                           uint64_t code_pa,
                           uint64_t stack_pa,
                           uint64_t data_pa,
                           uint64_t secret_pa_or_zero);

void mmu_enable(const ak_pagetable_t *initial_pt, uint16_t asid);
void mmu_switch_domain(const ak_pagetable_t *pt, uint16_t asid);
void mmu_flush_icache_all(void);

#endif /* AUTOKERNEL_MMU_PGTABLE_H */
