/* PL011 UART (QEMU virt @ 0x0900_0000) & PSCI Clean Shutdown. */
#ifndef AUTOKERNEL_MMU_UART_H
#define AUTOKERNEL_MMU_UART_H

#include <stdint.h>

void uart_putc(char c);
void uart_puts(const char *s);
void uart_put_u64(uint64_t v);
void uart_put_hex64(uint64_t v);

_Noreturn void psci_system_off(void);
_Noreturn void kernel_panic(const char *msg, uint64_t a, uint64_t b);

#endif /* AUTOKERNEL_MMU_UART_H */
