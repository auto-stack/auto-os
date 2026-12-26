#include "machine.h"

#ifndef __XTENSA_CALL0_ABI__
#error "OS126 requires Xtensa call0"
#endif

/* Offsets from ESP-IDF v5.5.2 components/soc/esp32s3/register/soc.
 * Use ROM UART0 and clock setup unchanged. The diagnostic owns no CPU1. */
extern uint32_t bss_start[], bss_end[];
extern const uint8_t os126_elf_hash[32];
int os126_schedule(void);

static void put(char ch)
{
    while (((REG(0x6000001c) >> 16) & 1023) >= 120) {}
    REG(0x60000000) = (unsigned char)ch;
}

void uart(const char *s)
{
    while (*s) put(*s++);
}

void uart_hex(uint32_t value)
{
    for (int i = 28; i >= 0; i -= 4) put("0123456789abcdef"[(value >> i) & 15]);
}

_Noreturn void fail(const char *reason)
{
    interrupts(0);
    uart("OS126 OWN FAIL ");
    uart(reason);
    uart("\n");
    for (;;) __asm__ volatile("nop");
}

void timer_start(uint32_t mode, uint64_t origin, uint64_t alarm)
{
    /* CPU0 TG0/T0: configure and load once for the entire run. No timing claim for the ROM clock. */
    REG(0x600c0018) |= BIT(13);
    REG(0x600c0020) &= ~BIT(13);
    REG(0x600c20c8) = 19;
    TIMER(0) = 40u << 13;
    TIMER(0) |= BIT(12); /* reset divider phase, timer_ll_set_clock_prescale */
    TIMER(0x1c) = (uint32_t)(origin >> 32);
    TIMER(0x18) = (uint32_t)origin;
    TIMER(0x20) = 1;
    TIMER(0x10) = (uint32_t)alarm;
    TIMER(0x14) = (uint32_t)(alarm >> 32);
    TIMER(0x7c) = 1;
    TIMER(0x70) = 1;
#ifndef OS126_MASK_IRQ
    interrupts(BIT(19));
#endif
    TIMER(0) = mode | ALARM;
    __asm__ volatile("memw" ::: "memory");
}

_Noreturn void os126_boot(void)
{
    for (volatile uint32_t *p = bss_start; p < bss_end; ++p) *p = 0;
    /* Take over from the ROM boot watchdog for this RAM-only diagnostic. */
    REG(0x600080b0) = 0x50d83aa1;
    REG(0x60008098) &= ~BIT(31);
    REG(0x600080b0) = 0;
    uart("OS126 OWN ELF=");
    static const char hex[] = "0123456789abcdef";
    for (unsigned i = 0; i < 32; ++i) {
        put(hex[os126_elf_hash[i] >> 4]);
        put(hex[os126_elf_hash[i] & 15]);
    }
    uart("\n");
    uint32_t prid, sp;
    __asm__ volatile("rsr.prid %0; mov %1, a1" : "=a"(prid), "=a"(sp));
    if ((prid & BIT(13)) || (sp & 15)) {
        uart("OS126 OWN FAIL CPU/STACK\n");
    } else if (os126_schedule() != 0) {
        uart("OS126 OWN FAIL ABI\n");
    } else {
        uart("OS126 OWN CPU=0 SP_ALIGN=16 ABI=6 DISPATCH=2,1,idle\n");
        os126_run();
    }
    for (;;) __asm__ volatile("nop");
}
