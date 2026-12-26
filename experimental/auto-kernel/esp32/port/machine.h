#pragma once
#include <stdint.h>

#define REG(addr) (*(volatile uint32_t *)(addr))
#define TIMER(off) REG(0x6001f000u + (off))
#define BIT(n) (1u << (n))

static inline void interrupts(uint32_t mask)
{
    __asm__ volatile("wsr %0, intenable; rsync" :: "a"(mask) : "memory");
}

void uart(const char *s);
void uart_hex(uint32_t value);
_Noreturn void fail(const char *reason);
_Noreturn void os126_run(void);
/* Up counter, automatic reload from zero. Alarm enable is self-clearing. */
#define PERIOD 10000u
#define FREE_RUNNING (BIT(31) | BIT(30) | (40u << 13))
#define PERIODIC (FREE_RUNNING | BIT(29))
#define ALARM BIT(10)
void timer_start(uint32_t mode, uint64_t origin, uint64_t alarm);

/* CPU0, only level 2 enabled. Save the full task PS for nested sections. */
static inline uint32_t lock_irq(void)
{
    uint32_t prior;
    __asm__ volatile("rsil %0, 2" : "=a"(prior) :: "memory");
    return prior;
}

static inline uint32_t ps_read(void)
{
    uint32_t ps;
    __asm__ volatile("rsr.ps %0" : "=a"(ps) :: "memory");
    return ps;
}

void unlock_irq(uint32_t prior);
