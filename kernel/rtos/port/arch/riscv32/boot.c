#include "machine.h"

extern uint32_t bss_start[], bss_end[];
extern const uint8_t os126_elf_hash[32];
int os126_schedule(void);

static void put(char ch)
{
    while (((UART_STAT >> 16) & 0xffu) >= 120u) {}
    UART_FIFO = (unsigned char)ch;
}

void uart(const char *s)
{
    while (*s) put(*s++);
}

void uart_hex(uint32_t value)
{
    for (int i = 28; i >= 0; i -= 4) put("0123456789abcdef"[(value >> i) & 15]);
}

void interrupts_off(void)
{
    lock_irq();
    soc_irq_disable_all();
    io_barrier();
}

_Noreturn void fail(const char *reason)
{
    interrupts_off();
    uart("OS126 OWN FAIL ");
    uart(reason);
    uart("\n");
    for (;;) __asm__ volatile("nop");
}

void timer_start(uint32_t mode, uint64_t origin, uint64_t alarm)
{
    soc_tg0_clk_enable();
    TIMER(0) = 40u << 13;
    TIMER(0) |= BIT(12); /* reset divider phase */
    TIMER(0x1c) = (uint32_t)(origin >> 32);
    TIMER(0x18) = (uint32_t)origin;
    TIMER(0x20) = 1;
    TIMER(0x10) = (uint32_t)alarm;
    TIMER(0x14) = (uint32_t)(alarm >> 32);
    TIMER(0x7c) = 1;
    TIMER(0x70) = 1;
#ifdef OS126_MASK_IRQ
    soc_irq_route_tg0(0);
#else
    soc_irq_route_tg0(1);
#endif
    TIMER(0) = mode | ALARM;
    io_barrier();
}

_Noreturn void os126_boot(void)
{
    for (volatile uint32_t *p = bss_start; p < bss_end; ++p) *p = 0;
    /* Take over from the ROM boot watchdog for this RAM-only diagnostic. */
    soc_irq_disable_all();
    REG(OS126_THR_ADDR) = OS126_THR_UNMASKED;
    REG(OS126_WDT_WPROT) = WDT_WKEY;
    REG(OS126_WDT_CFG0) &= ~BIT(31);
    REG(OS126_WDT_WPROT) = 0;

    uart("OS126 OWN ELF=");
    static const char hex[] = "0123456789abcdef";
    for (unsigned i = 0; i < 32; ++i) {
        put(hex[os126_elf_hash[i] >> 4]);
        put(hex[os126_elf_hash[i] & 15]);
    }
    uart("\n");

    uint32_t hartid, sp;
    __asm__ volatile("csrr %0, mhartid; mv %1, sp" : "=r"(hartid), "=r"(sp));
    if (hartid != 0 || (sp & 15u)) {
        uart("OS126 OWN FAIL CPU/STACK\n");
    } else if (os126_schedule() != 0) {
        uart("OS126 OWN FAIL ABI\n");
    } else {
        uart("OS126 OWN ARCH=riscv32 CHIP=" OS126_CHIP_NAME " CPU=0 SP_ALIGN=16 ABI=6 DISPATCH=2,1,idle\n");
        os126_run();
    }
    for (;;) __asm__ volatile("nop");
}
