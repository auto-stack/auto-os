/* AutoKernel MMU ARM64: Multi-Core SMP Bring-Up (PSCI CPU_ON + GICv3 SGI IPI + Spinlock). */
#ifndef AUTOKERNEL_MMU_SMP_H
#define AUTOKERNEL_MMU_SMP_H

#include <stdint.h>
#include "autokernel/ak_types.h"

typedef struct {
    volatile uint32_t locked;
} ak_spinlock_t;

void     ak_spin_lock(ak_spinlock_t *lock);
void     ak_spin_unlock(ak_spinlock_t *lock);
uint32_t arch_cpu_id(void);

ak_status_t smp_bringup_and_verify(void);

extern volatile uint32_t g_smp_cpus_online;
extern volatile uint32_t g_smp_ipi_rx;
extern volatile uint32_t g_smp_lock_counter;

#endif /* AUTOKERNEL_MMU_SMP_H */
