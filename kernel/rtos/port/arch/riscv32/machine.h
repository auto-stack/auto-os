#pragma once
#include <stdint.h>
#include "soc.h"

#ifndef __riscv
#error "OS126 RV32 port requires riscv32-esp-elf-gcc"
#endif
#ifdef __riscv_flen
#if !defined(__riscv_float_abi_soft)
#error "OS126 Phase 1 forbids hardware FP ABI in kernel tasks"
#endif
#endif

static inline void io_barrier(void)
{
    __asm__ volatile("fence iorw, iorw" ::: "memory");
}

static inline uint32_t mstatus_read(void)
{
    uint32_t v;
    __asm__ volatile("csrr %0, mstatus" : "=r"(v) :: "memory");
    return v;
}

/* Mask interrupts at threshold level 3 (blocks TG0/T0 at prio 2), matching
 * ESP-IDF's rv_utils_set_intlevel() on C3 INTC, C6 PLIC and P4 CLIC. */
static inline uint32_t lock_irq(void)
{
    uint32_t old_mie;
    __asm__ volatile("csrrci %0, mstatus, 8" : "=r"(old_mie) :: "memory");
    uint32_t old_thr = REG(OS126_THR_ADDR);
    REG(OS126_THR_ADDR) = OS126_THR_MASKED;
    io_barrier();
    if (old_mie & 8u) {
        __asm__ volatile("csrsi mstatus, 8" ::: "memory");
    }
    return old_thr == OS126_THR_MASKED;
}

static inline uint32_t irq_locked(void)
{
    return ((mstatus_read() & 8u) == 0u) || (REG(OS126_THR_ADDR) == OS126_THR_MASKED);
}

void unlock_irq(uint32_t prior);
void interrupts_off(void);

void uart(const char *s);
void uart_hex(uint32_t value);
_Noreturn void fail(const char *reason);
_Noreturn void os126_run(void);

/* Up counter, divider 40, alarm enable self-clears when triggered. */
#define FREE_RUNNING (BIT(31) | BIT(30) | (40u << 13))
#define ALARM BIT(10)
void timer_start(uint32_t mode, uint64_t origin, uint64_t alarm);
