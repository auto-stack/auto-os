/* AutoKernel MMU ARM64: Multi-Core SMP Bring-Up (PSCI CPU_ON + GICv3 SGI IPI + Spinlock). */
#ifndef AUTOKERNEL_MMU_SMP_H
#define AUTOKERNEL_MMU_SMP_H

#include <stdint.h>
#include "autokernel/ak_types.h"

#define AK_MAX_CPUS 2u

typedef struct {
    volatile uint32_t locked;
} ak_spinlock_t;

void     ak_spin_lock(ak_spinlock_t *lock);
void     ak_spin_unlock(ak_spinlock_t *lock);
uint32_t arch_cpu_id(void);

ak_status_t smp_bringup_and_verify(void);
void        smp_release_secondary_scheduler(void);
void        smp_wake_peer(uint32_t target_cpu);

extern volatile uint32_t g_smp_cpus_online;
extern volatile uint32_t g_smp_ipi_rx;
extern volatile uint32_t g_smp_lock_counter;
extern volatile uint32_t g_smp_shutdown;
extern volatile uint64_t g_smp_cpu1_el0_runs;
extern volatile uint64_t g_smp_cpu1_syscalls;
extern volatile uint64_t g_smp_tlb_shootdowns;

extern _Noreturn void ak_secondary_sched_loop(void);

#endif /* AUTOKERNEL_MMU_SMP_H */
