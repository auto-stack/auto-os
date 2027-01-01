/* SMP-Safe PL011 UART & PSCI SYSTEM_OFF (HVC conduit for QEMU virt TCG & KVM). */
#include "uart.h"
#include "smp.h"

#define PL011_BASE 0x09000000ULL
#define PL011_DR   (*(volatile uint32_t *)(PL011_BASE + 0x000u))
#define PL011_FR   (*(volatile uint32_t *)(PL011_BASE + 0x018u))
#define PL011_FR_TXFF (1u << 5)

static ak_spinlock_t g_uart_lock = { 0u };

static void uart_putc_raw(char c)
{
    while ((PL011_FR & PL011_FR_TXFF) != 0u) {}
    PL011_DR = (uint32_t)(uint8_t)c;
}

static void uart_puts_raw(const char *s)
{
    while (*s) {
        if (*s == '\n') {
            uart_putc_raw('\r');
        }
        uart_putc_raw(*s++);
    }
}

void uart_putc(char c)
{
    ak_spin_lock(&g_uart_lock);
    uart_putc_raw(c);
    ak_spin_unlock(&g_uart_lock);
}

void uart_puts(const char *s)
{
    ak_spin_lock(&g_uart_lock);
    uart_puts_raw(s);
    ak_spin_unlock(&g_uart_lock);
}

void uart_put_u64(uint64_t v)
{
    char rev[24];
    char out[24];
    int n = 0;
    if (v == 0u) {
        uart_puts("0");
        return;
    }
    while (v > 0u) {
        rev[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    for (int i = 0; i < n; ++i) {
        out[i] = rev[n - 1 - i];
    }
    out[n] = '\0';
    uart_puts(out);
}

void uart_put_hex64(uint64_t v)
{
    static const char HEX[] = "0123456789abcdef";
    char out[19];
    out[0] = '0';
    out[1] = 'x';
    int p = 2;
    for (int shift = 60; shift >= 0; shift -= 4) {
        out[p++] = HEX[(v >> shift) & 0xfu];
    }
    out[p] = '\0';
    uart_puts(out);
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
    static const char HEX[] = "0123456789abcdef";
    uart_puts_raw("AUTOKERNEL_MMU_PANIC ");
    uart_puts_raw(msg);
    uart_puts_raw(" a=0x");
    for (int s = 60; s >= 0; s -= 4) uart_putc_raw(HEX[(a >> s) & 0xfu]);
    uart_puts_raw(" b=0x");
    for (int s = 60; s >= 0; s -= 4) uart_putc_raw(HEX[(b >> s) & 0xfu]);
    uart_puts_raw("\n");
    psci_system_off();
}
