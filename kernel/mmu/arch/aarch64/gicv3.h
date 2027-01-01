/* ARMv8-A GICv3 + Generic Virtual Timer (CNTV, PPI 27) + Real WFI. */
#ifndef AUTOKERNEL_MMU_GICV3_H
#define AUTOKERNEL_MMU_GICV3_H

#include <stdint.h>
#include "autokernel/ak_time.h"

#define AK_CNTV_IRQ 27u

void    gicv3_init(void);
ak_ns_t arch_time_ns(void);
void    arch_timer_arm_ns(ak_ns_t delta_ns);
void    arch_timer_disarm(void);
uint32_t gicv3_ack_irq(void);
void    gicv3_eoi_irq(uint32_t intid);
void    arch_wfi_until_irq(void);

extern volatile uint64_t g_timer_irqs;
extern volatile uint64_t g_wfi_entries;

#endif /* AUTOKERNEL_MMU_GICV3_H */
