/* ARMv8-A 39-bit VA (T0SZ=25, 4 KiB granule, L1->L2->L3) MMU Implementation. */
#include "mmu.h"

#define DESC_VALID  (1ULL << 0)
#define DESC_TABLE  (1ULL << 1)
#define DESC_PAGE   (1ULL << 1)
#define DESC_AF     (1ULL << 10)
#define DESC_SH_IS  (3ULL << 8)
#define DESC_NG     (1ULL << 11) /* Non-Global (ASID-tagged user pages!) */

#define ATTR_DEVICE (0ULL << 2)  /* MAIR[0] = 0x00 Device-nGnRnE */
#define ATTR_NORMAL (1ULL << 2)  /* MAIR[1] = 0xFF Normal WB-WA */

/* AP[2:1] bits [7:6] */
#define AP_EL1_RW   (0ULL << 6)  /* EL1 RW, EL0 NO ACCESS */
#define AP_EL0_RW   (1ULL << 6)  /* EL1 RW, EL0 RW */
#define AP_EL1_RO   (2ULL << 6)  /* EL1 RO, EL0 NO ACCESS */
#define AP_EL0_RO   (3ULL << 6)  /* EL1 RO, EL0 RO */

#define PXN         (1ULL << 53)
#define UXN         (1ULL << 54)

static void zero_page(uint64_t *p)
{
    for (size_t i = 0; i < 512; ++i) {
        p[i] = 0ULL;
    }
}

void mmu_init_domain_table(ak_pagetable_t *pt,
                           uint64_t code_pa,
                           uint64_t stack_pa,
                           uint64_t data_pa,
                           uint64_t secret_pa_or_zero)
{
    zero_page(pt->l1);
    zero_page(pt->l2_low);
    zero_page(pt->l3_user);
    zero_page(pt->l3_secret);

    /* L1[0]: 0x0000_0000..0x3FFF_FFFF -> per-domain L2 table */
    pt->l1[0] = ((uint64_t)(uintptr_t)pt->l2_low) | DESC_VALID | DESC_TABLE;

    /* L1[1]: 0x4000_0000..0x7FFF_FFFF -> 1 GiB Normal RAM, EL1 RW ONLY (EL0 fault!), UXN=1 */
    pt->l1[1] = 0x40000000ULL | DESC_VALID | DESC_AF | DESC_SH_IS | ATTR_NORMAL | AP_EL1_RW | UXN;

    /* L2[64..79]: 0x0800_0000..0x09FF_FFFF -> Device MMIO (GICv3 + PL011 UART), EL1 ONLY! */
    for (uint64_t idx = 64; idx < 80; ++idx) {
        uint64_t pa = idx * 0x200000ULL;
        pt->l2_low[idx] = pa | DESC_VALID | DESC_AF | ATTR_DEVICE | AP_EL1_RW | PXN | UXN;
    }

    /* L2[128]: 0x1000_0000 -> L3 user table (code, stack, private data) */
    pt->l2_low[128] = ((uint64_t)(uintptr_t)pt->l3_user) | DESC_VALID | DESC_TABLE;

    /* 0x1000_0000: EL0 RO + Execute, PXN=1 (hardware W^X!) */
    pt->l3_user[0] = (code_pa & ~0xfffULL) | DESC_VALID | DESC_PAGE | DESC_AF |
                     DESC_SH_IS | DESC_NG | ATTR_NORMAL | AP_EL0_RO | PXN;

    /* 0x1000_1000: EL0 RW + Non-Execute (stack) */
    pt->l3_user[1] = (stack_pa & ~0xfffULL) | DESC_VALID | DESC_PAGE | DESC_AF |
                     DESC_SH_IS | DESC_NG | ATTR_NORMAL | AP_EL0_RW | PXN | UXN;

    /* 0x1000_2000: EL0 RW + Non-Execute (domain-private data page) */
    pt->l3_user[2] = (data_pa & ~0xfffULL) | DESC_VALID | DESC_PAGE | DESC_AF |
                     DESC_SH_IS | DESC_NG | ATTR_NORMAL | AP_EL0_RW | PXN | UXN;

    /* L2[256]: 0x2000_0000 -> optional secret page (mapped ONLY in Domain 1!) */
    if (secret_pa_or_zero != 0ULL) {
        pt->l2_low[256] = ((uint64_t)(uintptr_t)pt->l3_secret) | DESC_VALID | DESC_TABLE;
        pt->l3_secret[0] = (secret_pa_or_zero & ~0xfffULL) | DESC_VALID | DESC_PAGE | DESC_AF |
                           DESC_SH_IS | DESC_NG | ATTR_NORMAL | AP_EL0_RW | PXN | UXN;
    }
}

void mmu_flush_icache_all(void)
{
    __asm__ volatile("dsb ish; ic iallu; dsb ish; isb" ::: "memory");
}

void mmu_enable(const ak_pagetable_t *initial_pt, uint16_t asid)
{
    /* MAIR_EL1: Attr0=Device-nGnRnE (0x00), Attr1=Normal WB-WA (0xFF) */
    uint64_t mair = (0x00ULL << 0) | (0xffULL << 8);
    __asm__ volatile("msr mair_el1, %0" :: "r"(mair));

    /* Read physical address range from ID_AA64MMFR0_EL1[3:0] */
    uint64_t mmfr0;
    __asm__ volatile("mrs %0, id_aa64mmfr0_el1" : "=r"(mmfr0));
    uint64_t ips = mmfr0 & 0x7ULL;
    if (ips > 5ULL) {
        ips = 5ULL; /* clamp to 48-bit PA for TCR_EL1.IPS */
    }

    /* TCR_EL1: T0SZ=25 (39-bit VA), 4KiB TG0, Inner Shareable, WB-WA, EPD1=1 */
    uint64_t tcr = (25ULL << 0) |
                   (1ULL  << 8) |   /* IRGN0 = WB-WA */
                   (1ULL  << 10) |  /* ORGN0 = WB-WA */
                   (3ULL  << 12) |  /* SH0 = Inner Shareable */
                   (0ULL  << 14) |  /* TG0 = 4 KiB */
                   (1ULL  << 23) |  /* EPD1 = disable TTBR1 */
                   (ips   << 32);   /* IPS */
    __asm__ volatile("msr tcr_el1, %0" :: "r"(tcr));

    uint64_t ttbr0 = (((uint64_t)asid & 0xffULL) << 48) | ((uint64_t)(uintptr_t)initial_pt);
    __asm__ volatile("msr ttbr0_el1, %0" :: "r"(ttbr0));
    __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");

    uint64_t sctlr;
    __asm__ volatile("mrs %0, sctlr_el1" : "=r"(sctlr));
    sctlr |= (1ULL << 0) | (1ULL << 2) | (1ULL << 12); /* M=1, C=1, I=1 */
    sctlr &= ~(1ULL << 1);                             /* A=0 (allow unaligned) */
    __asm__ volatile("msr sctlr_el1, %0; isb" :: "r"(sctlr) : "memory");
    mmu_flush_icache_all();
}

void mmu_switch_domain(const ak_pagetable_t *pt, uint16_t asid)
{
    uint64_t ttbr0 = (((uint64_t)asid & 0xffULL) << 48) | ((uint64_t)(uintptr_t)pt);
    __asm__ volatile("dsb ish; msr ttbr0_el1, %0; isb; tlbi vmalle1is; dsb ish; isb"
                     :: "r"(ttbr0) : "memory");
}
