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
uint32_t timer_arm(void);
