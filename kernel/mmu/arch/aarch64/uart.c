/* PL011 UART & PSCI SYSTEM_OFF (HVC conduit for QEMU virt TCG & KVM). */
#include "uart.h"

#define PL011_BASE 0x09000000ULL
#define PL011_DR   (*(volatile uint32_t *)(PL011_BASE + 0x000u))
#define PL011_FR   (*(volatile uint32_t *)(PL011_BASE + 0x018u))
#define PL011_FR_TXFF (1u << 5)

void uart_putc(char c)
{
    while ((PL011_FR & PL011_FR_TXFF) != 0u) {}
    PL011_DR = (uint32_t)(uint8_t)c;
}

void uart_puts(const char *s)
{
    while (*s) {
        if (*s == '\n') {
            uart_putc('\r');
        }
        uart_putc(*s++);
    }
}

void uart_put_u64(uint64_t v)
{
    char buf[24];
    int n = 0;
    if (v == 0u) {
        uart_putc('0');
        return;
    }
    while (v > 0u) {
        buf[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n > 0) {
        uart_putc(buf[--n]);
    }
}

void uart_put_hex64(uint64_t v)
{
    static const char HEX[] = "0123456789abcdef";
    uart_puts("0x");
    for (int shift = 60; shift >= 0; shift -= 4) {
        uart_putc(HEX[(v >> shift) & 0xfu]);
    }
}

_Noreturn void psci_system_off(void)
{
    register uint64_t x0 __asm__("x0") = 0x84000008ULL; /* PSCI 0.2 SYSTEM_OFF */
    __asm__ volatile("hvc #0" : "+r"(x0) :: "memory");
    for (;;) {
        __asm__ volatile("wfi");
    }
}

_Noreturn void kernel_panic(const char *msg, uint64_t a, uint64_t b)
{
    uart_puts("AUTOKERNEL_MMU_PANIC ");
    uart_puts(msg);
    uart_puts(" a=");
    uart_put_hex64(a);
    uart_puts(" b=");
    uart_put_hex64(b);
    uart_puts("\n");
    psci_system_off();
}
