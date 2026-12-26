#pragma once
#include <stdint.h>

#define REG(addr) (*(volatile uint32_t *)(addr))
#define BIT(n) (1u << (n))
#define WDT_WKEY 0x50d83aa1u

/* Verified against ESP-IDF v5.5.2 components/soc/<chip>/register/soc. */
#if defined(OS126_CHIP_ESP32P4)
#define OS126_CHIP_NAME "esp32p4"
#define OS126_UART0_BASE 0x500ca000u
#define OS126_TIMG0_BASE 0x500c2000u
#define OS126_WDT_CFG0   0x50116000u
#define OS126_WDT_WPROT  0x50116018u
#define OS126_INTMTX_TG0 0x500d60b8u
#define OS126_CLIC_CFG   0x20800000u
#define OS126_CLIC_THR   0x20800008u
#define OS126_THR_ADDR   OS126_CLIC_THR
#define OS126_THR_UNMASKED 0u
#define OS126_THR_MASKED   (3u << 29)
#define OS126_CLIC_CTRL(i) (0x20801000u + 4u * (i))
#define OS126_IRQ_LINE   4u
#define OS126_CLIC_ID    (16u + OS126_IRQ_LINE)
#define OS126_USES_CLIC  1

static inline void soc_tg0_clk_enable(void)
{
    REG(0x500e601cu) |= BIT(21); /* HP_SYS_CLKRST_SOC_CLK_CTRL2: TIMERGRP0_APB_CLK_EN */
    REG(0x500e6094u) |= BIT(24); /* HP_SYS_CLKRST_PERI_CLK_CTRL20: TIMERGRP0_T0_CLK_EN */
}

static inline void soc_irq_disable_all(void)
{
    REG(OS126_CLIC_CTRL(OS126_CLIC_ID)) = 0;
}

static inline void soc_irq_route_tg0(int enable)
{
    REG(OS126_INTMTX_TG0) = OS126_IRQ_LINE;
    REG(OS126_CLIC_CFG) = (3u << 1); /* mnlbits = 3 */
    REG(OS126_CLIC_THR) = 0;
    /* IE=bit8, SHV=0 (non-vectored), level-triggered, level/pri=2 (bits 31:29). */
    REG(OS126_CLIC_CTRL(OS126_CLIC_ID)) = enable ? ((2u << 29) | BIT(8)) : 0u;
}

#elif defined(OS126_CHIP_ESP32C6)
#define OS126_CHIP_NAME "esp32c6"
#define OS126_UART0_BASE 0x60000000u
#define OS126_TIMG0_BASE 0x60008000u
#define OS126_WDT_CFG0   0x600b1c00u
#define OS126_WDT_WPROT  0x600b1c18u
#define OS126_INTMTX_TG0 0x600100ccu
#define OS126_PLIC_ENA   0x20001000u
#define OS126_PLIC_TYPE  0x20001004u
#define OS126_PLIC_PRI   (0x20001010u + 4u * OS126_IRQ_LINE)
#define OS126_PLIC_THR   0x20001090u
#define OS126_THR_ADDR   OS126_PLIC_THR
#define OS126_THR_UNMASKED 1u
#define OS126_THR_MASKED   3u
#define OS126_IRQ_LINE   4u
#define OS126_USES_CLIC  0

static inline void soc_tg0_clk_enable(void)
{
    REG(0x6009603cu) = (REG(0x6009603cu) | BIT(0)) & ~BIT(1); /* PCR_TIMERGROUP0_CONF */
}

static inline void soc_irq_disable_all(void)
{
    REG(OS126_PLIC_ENA) = 0;
}

static inline void soc_irq_route_tg0(int enable)
{
    REG(OS126_INTMTX_TG0) = OS126_IRQ_LINE;
    REG(OS126_PLIC_TYPE) &= ~BIT(OS126_IRQ_LINE);
    REG(OS126_PLIC_PRI) = 2u;
    REG(OS126_PLIC_THR) = 1u;
    REG(OS126_PLIC_ENA) = enable ? BIT(OS126_IRQ_LINE) : 0u;
}

#elif defined(OS126_CHIP_ESP32C3)
#define OS126_CHIP_NAME "esp32c3"
#define OS126_UART0_BASE 0x60000000u
#define OS126_TIMG0_BASE 0x6001f000u
#define OS126_WDT_CFG0   0x60008090u
#define OS126_WDT_WPROT  0x600080a8u
#define OS126_INT_TG0    0x600c2080u
#define OS126_INT_ENA    0x600c2104u
#define OS126_INT_TYPE   0x600c2108u
#define OS126_INT_PRI    (0x600c2114u + 4u * OS126_IRQ_LINE)
#define OS126_INT_THR    0x600c2194u
#define OS126_THR_ADDR   OS126_INT_THR
#define OS126_THR_UNMASKED 1u
#define OS126_THR_MASKED   3u
#define OS126_IRQ_LINE   4u
#define OS126_USES_CLIC  0

static inline void soc_tg0_clk_enable(void)
{
    REG(0x600c0010u) |= BIT(13);  /* SYSTEM_PERIP_CLK_EN0: TIMERGROUP */
    REG(0x600c0018u) &= ~BIT(13); /* SYSTEM_PERIP_RST_EN0: TIMERGROUP */
}

static inline void soc_irq_disable_all(void)
{
    REG(OS126_INT_ENA) = 0;
}

static inline void soc_irq_route_tg0(int enable)
{
    REG(OS126_INT_TG0) = OS126_IRQ_LINE;
    REG(OS126_INT_TYPE) &= ~BIT(OS126_IRQ_LINE);
    REG(OS126_INT_PRI) = 2u;
    REG(OS126_INT_THR) = 1u;
    REG(OS126_INT_ENA) = enable ? BIT(OS126_IRQ_LINE) : 0u;
}

#else
#error "Select one of OS126_CHIP_ESP32C3, OS126_CHIP_ESP32C6, or OS126_CHIP_ESP32P4"
#endif

#define TIMER(off) REG(OS126_TIMG0_BASE + (off))
#define UART_FIFO  REG(OS126_UART0_BASE + 0x00u)
#define UART_STAT  REG(OS126_UART0_BASE + 0x1cu)
