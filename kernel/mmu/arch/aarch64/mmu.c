/* ARMv8-A 39-bit VA (T0SZ=25, 4 KiB granule, L1->L2->L3) Dynamic Page Table & Reclamation. */
#include "mmu.h"
#include "palloc.h"

#define DESC_VALID  (1ULL << 0)
#define DESC_TABLE  (1ULL << 1)
#define DESC_PAGE   (1ULL << 1)
#define DESC_AF     (1ULL << 10)
#define DESC_SH_IS  (3ULL << 8)
#define DESC_NG     (1ULL << 11) /* Non-Global (ASID-tagged user pages!) */

#define ATTR_DEVICE (0ULL << 2)  /* MAIR[0] = 0x00 Device-nGnRnE */
#define ATTR_NORMAL (1ULL << 2)  /* MAIR[1] = 0xFF Normal WB-WA */

#define AP_EL1_RW   (0ULL << 6)  /* EL1 RW, EL0 NO ACCESS */
#define AP_EL0_RW   (1ULL << 6)  /* EL1 RW, EL0 RW */
#define AP_EL0_RO   (3ULL << 6)  /* EL1 RO, EL0 RO */

#define PXN         (1ULL << 53)
#define UXN         (1ULL << 54)
#define PTE_COW     (1ULL << 55) /* OS software bit: Copy-on-Write shared writable page */

#define AP_MASK     (3ULL << 6)
#define DESC_ADDR_MASK 0x0000FFFFFFFFF000ULL

volatile uint64_t g_cow_faults_resolved = 0ULL;

/* Static kernel-only base table (used while booting, loading ELF from VirtIO, or reclaiming domains) */
static uint64_t g_kernel_l1[512] __attribute__((aligned(4096)));
static uint64_t g_kernel_l2_low[512] __attribute__((aligned(4096)));

static void populate_kernel_mappings(uint64_t *l1, uint64_t *l2_low)
{
    /* L1[0]: 0x0000_0000..0x3FFF_FFFF -> L2 table */
    l1[0] = ((uint64_t)(uintptr_t)l2_low) | DESC_VALID | DESC_TABLE;

    /* L1[1]: 0x4000_0000..0x7FFF_FFFF -> 1 GiB Normal RAM, EL1 RW ONLY, UXN=1 */
    l1[1] = 0x40000000ULL | DESC_VALID | DESC_AF | DESC_SH_IS | ATTR_NORMAL | AP_EL1_RW | UXN;

    /* L2[64..95]: 0x0800_0000..0x0BFF_FFFF -> Device MMIO (GICv3, PL011 UART, VirtIO-MMIO), EL1 ONLY! */
    for (uint64_t idx = 64; idx < 96; ++idx) {
        uint64_t pa = idx * 0x200000ULL;
        l2_low[idx] = pa | DESC_VALID | DESC_AF | ATTR_DEVICE | AP_EL1_RW | PXN | UXN;
    }
}

void mmu_flush_icache_all(void)
{
    __asm__ volatile("dsb ish; ic iallu; dsb ish; isb" ::: "memory");
}

void mmu_enable_kernel_base_secondary(void)
{
    uint64_t mair = (0x00ULL << 0) | (0xffULL << 8);
    __asm__ volatile("msr mair_el1, %0" :: "r"(mair));

    uint64_t mmfr0;
    __asm__ volatile("mrs %0, id_aa64mmfr0_el1" : "=r"(mmfr0));
    uint64_t ips = mmfr0 & 0x7ULL;
    if (ips > 5ULL) {
        ips = 5ULL;
    }

    uint64_t tcr = (25ULL << 0) | (1ULL << 8) | (1ULL << 10) |
                   (3ULL << 12) | (0ULL << 14) | (1ULL << 23) | (ips << 32);
    __asm__ volatile("msr tcr_el1, %0" :: "r"(tcr));

    uint64_t ttbr0 = (uint64_t)(uintptr_t)g_kernel_l1;
    __asm__ volatile("msr ttbr0_el1, %0" :: "r"(ttbr0));
    __asm__ volatile("dsb ish; tlbi vmalle1; dsb ish; isb" ::: "memory");

    uint64_t sctlr;
    __asm__ volatile("mrs %0, sctlr_el1" : "=r"(sctlr));
    sctlr |= (1ULL << 0) | (1ULL << 2) | (1ULL << 12);
    sctlr &= ~(1ULL << 1);
    __asm__ volatile("msr sctlr_el1, %0; isb" :: "r"(sctlr) : "memory");
    mmu_flush_icache_all();
}

void mmu_enable_kernel_base(void)
{
    for (size_t i = 0; i < 512; ++i) {
        g_kernel_l1[i] = 0ULL;
        g_kernel_l2_low[i] = 0ULL;
    }
    populate_kernel_mappings(g_kernel_l1, g_kernel_l2_low);
    mmu_enable_kernel_base_secondary();
}

ak_status_t mmu_create_domain_table(ak_pagetable_t *pt)
{
    if (!pt) {
        return AK_EINVAL;
    }
    uint64_t l1_pa = palloc_alloc_page();
    if (!l1_pa) {
        return AK_ENOMEM;
    }
    uint64_t l2_pa = palloc_alloc_page();
    if (!l2_pa) {
        palloc_free_page(l1_pa);
        return AK_ENOMEM;
    }
    populate_kernel_mappings((uint64_t *)(uintptr_t)l1_pa, (uint64_t *)(uintptr_t)l2_pa);
    pt->l1_pa = l1_pa;
    return AK_OK;
}

ak_status_t mmu_clone_cow_table(ak_pagetable_t *src, ak_pagetable_t *dst)
{
    if (!src || !src->l1_pa || !dst) {
        return AK_EINVAL;
    }
    ak_status_t rc = mmu_create_domain_table(dst);
    if (rc != AK_OK) {
        return rc;
    }

    uint64_t *src_l1 = (uint64_t *)(uintptr_t)src->l1_pa;
    uint64_t *src_l2 = (uint64_t *)(uintptr_t)(src_l1[0] & DESC_ADDR_MASK);
    uint64_t *dst_l1 = (uint64_t *)(uintptr_t)dst->l1_pa;
    uint64_t *dst_l2 = (uint64_t *)(uintptr_t)(dst_l1[0] & DESC_ADDR_MASK);

    for (uint64_t i = 0; i < 512; ++i) {
        /* Skip MMIO block descriptors */
        if ((src_l2[i] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) {
            continue;
        }
        uint64_t dst_l3_pa = palloc_alloc_page();
        if (!dst_l3_pa) {
            mmu_destroy_domain_table(dst);
            return AK_ENOMEM;
        }
        dst_l2[i] = dst_l3_pa | DESC_VALID | DESC_TABLE;

        uint64_t *src_l3 = (uint64_t *)(uintptr_t)(src_l2[i] & DESC_ADDR_MASK);
        uint64_t *dst_l3 = (uint64_t *)(uintptr_t)dst_l3_pa;
        for (uint64_t j = 0; j < 512; ++j) {
            uint64_t pte = src_l3[j];
            if ((pte & 0x3ULL) != (DESC_VALID | DESC_PAGE)) {
                continue;
            }
            /* Demote writable user pages to Read-Only + PTE_COW in BOTH parent & child! */
            if ((pte & AP_MASK) == AP_EL0_RW) {
                pte = (pte & ~AP_MASK) | AP_EL0_RO | PTE_COW;
                src_l3[j] = pte;
            }
            dst_l3[j] = pte;
            palloc_retain_page(pte & DESC_ADDR_MASK);
        }
    }

    __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");
    return AK_OK;
}

ak_status_t mmu_handle_cow_fault(ak_pagetable_t *pt, uint64_t fault_va)
{
    if (!pt || !pt->l1_pa) {
        return AK_EFAULT;
    }
    uint64_t va = fault_va & ~(AK_PAGE_SIZE - 1ULL);
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) {
        return AK_EFAULT;
    }

    uint64_t *l1 = (uint64_t *)(uintptr_t)pt->l1_pa;
    if ((l1[0] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) return AK_EFAULT;
    uint64_t *l2 = (uint64_t *)(uintptr_t)(l1[0] & DESC_ADDR_MASK);
    if ((l2[l2_idx] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) return AK_EFAULT;
    uint64_t *l3 = (uint64_t *)(uintptr_t)(l2[l2_idx] & DESC_ADDR_MASK);
    uint64_t pte = l3[l3_idx];
    if ((pte & 0x3ULL) != (DESC_VALID | DESC_PAGE) || (pte & PTE_COW) == 0ULL) {
        return AK_EFAULT;
    }

    uint64_t old_pa = pte & DESC_ADDR_MASK;
    uint16_t refs = palloc_page_refcount(old_pa);
    if (refs <= 1u) {
        /* Sole remaining owner: promote back to RW in place without copying */
        l3[l3_idx] = (pte & ~(AP_MASK | PTE_COW)) | AP_EL0_RW;
    } else {
        uint64_t new_pa = palloc_alloc_page();
        if (!new_pa) {
            return AK_ENOMEM;
        }
        const uint64_t *src = (const uint64_t *)(uintptr_t)old_pa;
        uint64_t *dst = (uint64_t *)(uintptr_t)new_pa;
        for (size_t k = 0; k < 512; ++k) {
            dst[k] = src[k];
        }
        l3[l3_idx] = (pte & ~(DESC_ADDR_MASK | AP_MASK | PTE_COW)) | new_pa | AP_EL0_RW;
        palloc_free_page(old_pa);
    }

    __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");
    __atomic_fetch_add(&g_cow_faults_resolved, 1ULL, __ATOMIC_RELAXED);
    return AK_OK;
}

ak_status_t mmu_map_user_page(ak_pagetable_t *pt, uint64_t va, uint64_t pa, uint32_t perm)
{
    if (!pt || !pt->l1_pa || (va & 0xfffULL) || (pa & 0xfffULL)) {
        return AK_EINVAL;
    }
    /* Enforce hardware W^X: reject pages that are BOTH writable and executable! */
    if ((perm & AK_MAP_WRITE) && (perm & AK_MAP_EXEC)) {
        return AK_EPERM;
    }
    /* User VA must stay within L1[0] (0x0000_0000..0x3FFF_FFFF) and outside MMIO (0x0800_0000..0x0BFF_FFFF) */
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) {
        return AK_EPERM;
    }

    uint64_t *l1 = (uint64_t *)(uintptr_t)pt->l1_pa;
    uint64_t *l2 = (uint64_t *)(uintptr_t)(l1[0] & DESC_ADDR_MASK);
    uint64_t l3_pa = 0ULL;
    if ((l2[l2_idx] & DESC_VALID) == 0ULL) {
        l3_pa = palloc_alloc_page();
        if (!l3_pa) {
            return AK_ENOMEM;
        }
        l2[l2_idx] = l3_pa | DESC_VALID | DESC_TABLE;
    } else {
        l3_pa = l2[l2_idx] & DESC_ADDR_MASK;
    }

    uint64_t *l3 = (uint64_t *)(uintptr_t)l3_pa;
    uint64_t ap = (perm & AK_MAP_WRITE) ? AP_EL0_RW : AP_EL0_RO;
    uint64_t uxn = (perm & AK_MAP_EXEC) ? 0ULL : UXN;
    l3[l3_idx] = (pa & DESC_ADDR_MASK) | DESC_VALID | DESC_PAGE | DESC_AF |
                 DESC_SH_IS | DESC_NG | ATTR_NORMAL | ap | PXN | uxn;
    return AK_OK;
}

ak_status_t mmu_unmap_user_page(ak_pagetable_t *pt, uint64_t va)
{
    if (!pt || !pt->l1_pa || (va & 0xfffULL)) {
        return AK_EINVAL;
    }
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) {
        return AK_EINVAL;
    }
    uint64_t *l1 = (uint64_t *)(uintptr_t)pt->l1_pa;
    if ((l1[0] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) {
        return AK_EINVAL;
    }
    uint64_t *l2 = (uint64_t *)(uintptr_t)(l1[0] & DESC_ADDR_MASK);
    if ((l2[l2_idx] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) {
        return AK_EINVAL;
    }
    uint64_t *l3 = (uint64_t *)(uintptr_t)(l2[l2_idx] & DESC_ADDR_MASK);
    if ((l3[l3_idx] & 0x3ULL) != (DESC_VALID | DESC_PAGE)) {
        return AK_EINVAL;
    }
    uint64_t pa = l3[l3_idx] & DESC_ADDR_MASK;
    l3[l3_idx] = 0ULL;
    __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");
    palloc_free_page(pa);
    return AK_OK;
}

uint64_t mmu_va_to_pa_kernel(const ak_pagetable_t *pt, uint64_t va)
{
    if (!pt || !pt->l1_pa) {
        return 0ULL;
    }
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) {
        return 0ULL;
    }
    const uint64_t *l1 = (const uint64_t *)(uintptr_t)pt->l1_pa;
    if ((l1[0] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) return 0ULL;
    const uint64_t *l2 = (const uint64_t *)(uintptr_t)(l1[0] & DESC_ADDR_MASK);
    if ((l2[l2_idx] & 0x3ULL) != (DESC_VALID | DESC_TABLE)) return 0ULL;
    const uint64_t *l3 = (const uint64_t *)(uintptr_t)(l2[l2_idx] & DESC_ADDR_MASK);
    if ((l3[l3_idx] & 0x3ULL) != (DESC_VALID | DESC_PAGE)) return 0ULL;
    return (l3[l3_idx] & DESC_ADDR_MASK) | (va & 0xfffULL);
}

void mmu_destroy_domain_table(ak_pagetable_t *pt)
{
    if (!pt || !pt->l1_pa) {
        return;
    }
    uint64_t *l1 = (uint64_t *)(uintptr_t)pt->l1_pa;
    uint64_t l2_pa = l1[0] & DESC_ADDR_MASK;
    if (l2_pa) {
        uint64_t *l2 = (uint64_t *)(uintptr_t)l2_pa;
        for (uint64_t i = 0; i < 512; ++i) {
            /* Skip MMIO block descriptors (bits[1:0] == 0b01) */
            if ((l2[i] & 0x3ULL) == (DESC_VALID | DESC_TABLE)) {
                uint64_t l3_pa = l2[i] & DESC_ADDR_MASK;
                uint64_t *l3 = (uint64_t *)(uintptr_t)l3_pa;
                for (uint64_t j = 0; j < 512; ++j) {
                    if ((l3[j] & 0x3ULL) == (DESC_VALID | DESC_PAGE)) {
                        palloc_free_page(l3[j] & DESC_ADDR_MASK);
                    }
                }
                palloc_free_page(l3_pa);
            }
        }
        palloc_free_page(l2_pa);
    }
    palloc_free_page(pt->l1_pa);
    pt->l1_pa = 0ULL;
}

void mmu_switch_domain(const ak_pagetable_t *pt, uint16_t asid)
{
    uint64_t ttbr0 = (((uint64_t)asid & 0xffULL) << 48) | pt->l1_pa;
    __asm__ volatile("dsb ish; msr ttbr0_el1, %0; isb; tlbi vmalle1is; dsb ish; isb"
                     :: "r"(ttbr0) : "memory");
}

void mmu_switch_to_kernel_base(void)
{
    uint64_t ttbr0 = (uint64_t)(uintptr_t)g_kernel_l1;
    __asm__ volatile("dsb ish; msr ttbr0_el1, %0; isb; tlbi vmalle1is; dsb ish; isb"
                     :: "r"(ttbr0) : "memory");
}
