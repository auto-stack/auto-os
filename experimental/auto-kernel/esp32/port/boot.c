#include <stdint.h>

#ifndef __XTENSA_CALL0_ABI__
#error "OS126 requires Xtensa call0"
#endif

/* Offsets from ESP-IDF v5.5.2 components/soc/esp32s3/register/soc.
 * Use ROM UART0 and clock setup unchanged. The diagnostic owns no CPU1. */
#define REG(addr) (*(volatile uint32_t *)(addr))
#define TIMER(off) REG(0x6001f000u + (off))
#define BIT(n) (1u << (n))

extern uint32_t bss_start[], bss_end[];
extern const uint8_t os126_elf_hash[32];
volatile uint32_t irq_count;
int os126_schedule(void);

static void put(char ch)
{
    while (((REG(0x6000001c) >> 16) & 1023) >= 120) {}
    REG(0x60000000) = (unsigned char)ch;
}

static void uart(const char *s)
{
    while (*s) put(*s++);
}

static inline void interrupts(uint32_t mask)
{
    __asm__ volatile("wsr %0, intenable; rsync" :: "a"(mask) : "memory");
}

static int timer_probe(void)
{
    /* Single shot TG0/T0. No timing claim for the ROM clock. */
    REG(0x600c0018) |= BIT(13);
    REG(0x600c0020) &= ~BIT(13);
    REG(0x600c20c8) = 19;
    TIMER(0) = 40u << 13;
    TIMER(0) |= BIT(12); /* reset divider phase, timer_ll_set_clock_prescale */
    TIMER(0x18) = TIMER(0x1c) = 0;
    TIMER(0x20) = 1;
    TIMER(0x10) = 2000;
    TIMER(0x14) = 0;
    TIMER(0x7c) = 1;
    TIMER(0x70) = 1;
#ifndef OS126_MASK_IRQ
    interrupts(BIT(19));
#endif
    TIMER(0) = BIT(31) | BIT(30) | (40u << 13) | BIT(10);
    for (uint32_t i = 0; !irq_count && i < 1000000; ++i) {}
    interrupts(0);
    TIMER(0) = 0;
    uint32_t raw = TIMER(0x74) & 1;
    uint32_t pending = TIMER(0x78) & 1;
    if (!irq_count && raw && pending) {
        uart("OS126 OWN PENDING=1 COUNT=0\n");
        TIMER(0x7c) = 1;
    }
    return irq_count == 1 && !raw && !pending;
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
        if (timer_probe()) {
            uart("OS126 OWN TG0_T0=1 ACK=1 RETURN=1\nOS126 OWN PASS\n");
        } else {
            uart("OS126 OWN FAIL IRQ\n");
        }
    }
    for (;;) __asm__ volatile("nop");
}
