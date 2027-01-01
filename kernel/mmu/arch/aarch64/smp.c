/* AutoKernel MMU ARM64: Multi-Core SMP (PSCI CPU_ON 0xC4000003 + GICv3 SGI 0 + LDXR/STXR Spinlock). */
#include "smp.h"
#include "mmu.h"
#include "gicv3.h"
#include "uart.h"

#define PSCI_CPU_ON_64 0xC4000003ULL

extern void ak_secondary_entry(void);

volatile uint32_t g_smp_cpus_online = 1u;
volatile uint32_t g_smp_ipi_rx = 0u;
volatile uint32_t g_smp_lock_counter = 0u;

static volatile uint32_t g_cpu1_ready = 0u;
static volatile uint32_t g_cpu1_done = 0u;
static ak_spinlock_t     g_smp_test_lock = { 0u };

uint32_t arch_cpu_id(void)
{
    uint64_t mpidr;
    __asm__ volatile("mrs %0, mpidr_el1" : "=r"(mpidr));
    return (uint32_t)(mpidr & 0xffu);
}

void ak_spin_lock(ak_spinlock_t *lock)
{
    while (__atomic_test_and_set(&lock->locked, __ATOMIC_ACQUIRE)) {
        __asm__ volatile("yield" ::: "memory");
    }
}

void ak_spin_unlock(ak_spinlock_t *lock)
{
    __atomic_clear(&lock->locked, __ATOMIC_RELEASE);
}

static int64_t psci_cpu_on(uint64_t target_mpidr, uint64_t entry_pa, uint64_t ctx_id)
{
    register uint64_t x0 __asm__("x0") = PSCI_CPU_ON_64;
    register uint64_t x1 __asm__("x1") = target_mpidr;
    register uint64_t x2 __asm__("x2") = entry_pa;
    register uint64_t x3 __asm__("x3") = ctx_id;
    __asm__ volatile("hvc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3) : "memory");
    return (int64_t)x0;
}

/* Entry point called by boot.S on Secondary Core CPU 1 after PSCI CPU_ON! */
void ak_secondary_main(uint64_t cpu_id)
{
    mmu_enable_kernel_base_secondary();
    gicv3_init_secondary((uint32_t)cpu_id);

    __atomic_fetch_add(&g_smp_cpus_online, 1u, __ATOMIC_SEQ_CST);
    __atomic_store_n(&g_cpu1_ready, 1u, __ATOMIC_RELEASE);

    /* Wait in real hardware WFI until CPU 0 sends GICv3 SGI 0 IPI!
     * Keep DAIF.I=1 across WFI (ARMv8 WFI still wakes on enabled pending GIC IRQs)
     * then unmask briefly so an SGI arriving before WFI can never cause a lost wakeup. */
    while (__atomic_load_n(&g_smp_ipi_rx, __ATOMIC_ACQUIRE) == 0u) {
        __asm__ volatile("dsb sy; wfi; msr daifclr, #2; isb; msr daifset, #2; isb" ::: "memory");
    }

    /* Exercise real cross-core atomic spinlock contention with CPU 0 */
    for (uint32_t i = 0; i < 64u; ++i) {
        ak_spin_lock(&g_smp_test_lock);
        g_smp_lock_counter += 1u;
        ak_spin_unlock(&g_smp_test_lock);
    }

    __atomic_store_n(&g_cpu1_done, 1u, __ATOMIC_RELEASE);
    for (;;) {
        __asm__ volatile("wfi");
    }
}

ak_status_t smp_bringup_and_verify(void)
{
    int64_t rc = psci_cpu_on(1ULL, (uint64_t)(uintptr_t)ak_secondary_entry, 1ULL);
    if (rc != 0) {
        /* Single-core QEMU (-smp 1) returns PSCI_INVALID_PARAMETERS (-2) gracefully */
        return AK_EAGAIN;
    }

    for (uint32_t spin = 0; spin < 5000000u; ++spin) {
        if (__atomic_load_n(&g_cpu1_ready, __ATOMIC_ACQUIRE) != 0u) {
            break;
        }
        __asm__ volatile("yield");
    }
    if (!__atomic_load_n(&g_cpu1_ready, __ATOMIC_ACQUIRE)) {
        return AK_ETIMEDOUT;
    }

    /* Send real GICv3 SGI 0 IPI from CPU 0 -> CPU 1! */
    gicv3_send_sgi(1u, AK_SGI_IPI_IRQ);

    /* Simultaneously contend on g_smp_test_lock from CPU 0 (64 + 64 == 128 exact!) */
    for (uint32_t i = 0; i < 64u; ++i) {
        ak_spin_lock(&g_smp_test_lock);
        g_smp_lock_counter += 1u;
        ak_spin_unlock(&g_smp_test_lock);
    }

    for (uint32_t spin = 0; spin < 5000000u; ++spin) {
        if (__atomic_load_n(&g_cpu1_done, __ATOMIC_ACQUIRE) != 0u) {
            break;
        }
        __asm__ volatile("yield");
    }
    if (!__atomic_load_n(&g_cpu1_done, __ATOMIC_ACQUIRE) ||
        g_smp_ipi_rx < 1u || g_smp_lock_counter != 128u) {
        return AK_EFAULT;
    }

    uart_puts("[SMP] CPU 1 online via PSCI CPU_ON, GICv3 SGI IPI rx=");
    uart_put_u64(g_smp_ipi_rx);
    uart_puts(" spinlock_sum=");
    uart_put_u64(g_smp_lock_counter);
    uart_puts(" cpus=");
    uart_put_u64(g_smp_cpus_online);
    uart_puts("\n");
    return AK_OK;
}
