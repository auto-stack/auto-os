/* ARMv8-A GICv3 (QEMU virt GICD=0x0800_0000, GICR=0x080A_0000) + CNTV IRQ 27 + Real WFI. */
#include "gicv3.h"

#define GICD_BASE       0x08000000ULL
#define GICR_RD_BASE    0x080A0000ULL
#define GICR_SGI_BASE   0x080B0000ULL

#define REG32(addr) (*(volatile uint32_t *)(addr))

#define GICD_CTLR       REG32(GICD_BASE + 0x0000u)
#define GICR_WAKER      REG32(GICR_RD_BASE + 0x0014u)
#define GICR_IGROUPR0   REG32(GICR_SGI_BASE + 0x0080u)
#define GICR_ISENABLER0 REG32(GICR_SGI_BASE + 0x0100u)
#define GICR_IPRIORITYR(n) (*(volatile uint8_t *)(GICR_SGI_BASE + 0x0400u + (n)))

static uint64_t g_cntfrq = 62500000ULL;
static uint64_t g_boot_cnt = 0ULL;
volatile uint64_t g_timer_irqs = 0ULL;
volatile uint64_t g_wfi_entries = 0ULL;

static inline uint64_t read_cntvct(void)
{
    uint64_t v;
    __asm__ volatile("isb; mrs %0, cntvct_el0" : "=r"(v));
    return v;
}

static inline uint64_t read_cntfrq(void)
{
    uint64_t v;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(v));
    return v;
}

void gicv3_init(void)
{
    uint64_t freq = read_cntfrq();
    if (freq > 0u) {
        g_cntfrq = freq;
    }
    g_boot_cnt = read_cntvct();

    /* Disable CNTV before unmasking */
    arch_timer_disarm();

    /* Enable GICD Group 1 NS + Affinity Routing (ARE_NS) */
    GICD_CTLR = (1u << 4) | (1u << 1);
    __asm__ volatile("dsb sy; isb" ::: "memory");

    /* Wake CPU0 Redistributor */
    GICR_WAKER &= ~(1u << 1);
    while ((GICR_WAKER & (1u << 2)) != 0u) {}

    /* Configure PPI 27 (CNTV) as Group 1 NS, priority 0x80, enabled */
    GICR_IGROUPR0 |= (1u << AK_CNTV_IRQ);
    GICR_IPRIORITYR(AK_CNTV_IRQ) = 0x80u;
    GICR_ISENABLER0 = (1u << AK_CNTV_IRQ);
    __asm__ volatile("dsb sy; isb" ::: "memory");

    /* Enable GICv3 CPU system register interface */
    uint64_t sre;
    __asm__ volatile("mrs %0, s3_0_c12_c12_5" : "=r"(sre));
    sre |= 1ULL;
    __asm__ volatile("msr s3_0_c12_c12_5, %0; isb" :: "r"(sre));

    uint64_t pmr = 0xffULL;
    uint64_t bpr = 0ULL;
    uint64_t grp1 = 1ULL;
    __asm__ volatile("msr s3_0_c4_c6_0, %0" :: "r"(pmr));   /* ICC_PMR_EL1 */
    __asm__ volatile("msr s3_0_c12_c12_3, %0" :: "r"(bpr)); /* ICC_BPR1_EL1 */
    __asm__ volatile("msr s3_0_c12_c12_7, %0; isb" :: "r"(grp1)); /* ICC_IGRPEN1_EL1 */
}

ak_ns_t arch_time_ns(void)
{
    uint64_t delta = read_cntvct() - g_boot_cnt;
    /* Split sec + sub-sec to avoid 64-bit overflow */
    uint64_t sec = delta / g_cntfrq;
    uint64_t rem = delta % g_cntfrq;
    return sec * 1000000000ULL + (rem * 1000000000ULL) / g_cntfrq;
}

void arch_timer_arm_ns(ak_ns_t delta_ns)
{
    uint64_t ticks = (delta_ns * g_cntfrq) / 1000000000ULL;
    if (ticks < 1u) {
        ticks = 1u;
    }
    if (ticks > 0x7fffffffULL) {
        ticks = 0x7fffffffULL;
    }
    uint64_t ctl = 1ULL; /* ENABLE=1, IMASK=0 */
    __asm__ volatile("msr cntv_tval_el0, %0" :: "r"(ticks));
    __asm__ volatile("msr cntv_ctl_el0, %0; isb" :: "r"(ctl));
}

void arch_timer_disarm(void)
{
    uint64_t ctl = 2ULL; /* ENABLE=0, IMASK=1 */
    __asm__ volatile("msr cntv_ctl_el0, %0; isb" :: "r"(ctl));
}

uint32_t gicv3_ack_irq(void)
{
    uint64_t iar;
    __asm__ volatile("mrs %0, s3_0_c12_c12_0" : "=r"(iar)); /* ICC_IAR1_EL1 */
    return (uint32_t)(iar & 0xffffffu);
}

void gicv3_eoi_irq(uint32_t intid)
{
    uint64_t v = (uint64_t)intid;
    __asm__ volatile("msr s3_0_c12_c12_1, %0; isb" :: "r"(v)); /* ICC_EOIR1_EL1 */
}

void arch_wfi_until_irq(void)
{
    g_wfi_entries += 1u;
    /* Unmask IRQ, sleep in real hardware WFI, then re-mask IRQ on return */
    __asm__ volatile("msr daifclr, #2; isb; wfi; msr daifset, #2; isb" ::: "memory");
}
