/* Standalone EL0 User ELF64 #2 ("rogue.elf"):
 * Loaded dynamically off VirtIO-MMIO disk via real ELF64 loader.
 * Receives 770 via Completion Ring, replies 888 (triggering alpha's Upcall),
 * verifies unauthorized disk write is denied (AK_EPERM), then triggers real
 * hardware EL0 Data Abort on 0x2000_0000 to verify fault containment & frame reclamation. */
#include <stdint.h>
#include "syscall.h"
#include "mmu.h"
#include "autokernel/ak_types.h"

static inline int64_t sys3(uint64_t num, uint64_t a0, uint64_t a1, uint64_t a2)
{
    register uint64_t x0 __asm__("x0") = a0;
    register uint64_t x1 __asm__("x1") = a1;
    register uint64_t x2 __asm__("x2") = a2;
    register uint64_t x8 __asm__("x8") = num;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
    return (int64_t)x0;
}

static inline int64_t sys_poll(uint64_t *src_out, uint64_t *v0_out, uint64_t *v1_out)
{
    register uint64_t x0 __asm__("x0") = 0;
    register uint64_t x1 __asm__("x1") = 0;
    register uint64_t x2 __asm__("x2") = 0;
    register uint64_t x3 __asm__("x3") = 0;
    register uint64_t x8 __asm__("x8") = AK_SYS_RING_POLL;
    __asm__ volatile("svc #0" : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3) : "r"(x8) : "memory");
    *src_out = x1;
    *v0_out = x2;
    *v1_out = x3;
    return (int64_t)x0;
}

static uint64_t g_rogue_data = 0x524F47554532ULL;

__attribute__((section(".text.entry")))
void _user_start(uint64_t domain_id)
{
    volatile uint64_t *priv = (volatile uint64_t *)AK_USER_DATA_VA;
    if (g_rogue_data != 0x524F47554532ULL || *priv != (0xD0000000ULL | domain_id)) {
        sys3(AK_SYS_EXIT, 31, 0, 0);
    }

    /* 1. Pop rewritten IPC message (770) from our Completion Ring (may run concurrently with alpha on CPU 0!) */
    uint64_t src = 0, v0 = 0, v1 = 0;
    int64_t prc = (int64_t)AK_EAGAIN;
    for (int tries = 0; tries < 200000; ++tries) {
        prc = sys_poll(&src, &v0, &v1);
        if (prc == (int64_t)AK_OK) {
            break;
        }
        sys3(AK_SYS_YIELD, 0, 0, 0);
    }
    if (prc != (int64_t)AK_OK || src != 1 || v0 != 770 || v1 != 0xBEEF) {
        sys3(AK_SYS_EXIT, 32, v0, v1);
    }

    /* 2. Negative controls: rogue has NO disk or GPU capability -> MUST return AK_EPERM */
    if (sys3(AK_SYS_DISK_WITNESS, 2, 0, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 33, 0, 0);
    }
    if (sys3(AK_SYS_FB_PRESENT, 3, 0, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 35, 0, 0);
    }

    /* 3. Reply 888 back to alpha's Completion Ring -> triggers alpha's EL0 Upcall! */
    if (sys3(AK_SYS_IPC_SEND, 0, 888, v0) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 34, 0, 0);
    }
    sys3(AK_SYS_LOG, 9, v0, 888);

    /* 4. INTENTIONAL MEMORY ATTACK: read alpha's unmapped secret page 0x2000_0000! */
    volatile uint64_t *forbidden = (volatile uint64_t *)AK_USER_SECRET_VA;
    uint64_t stolen = *forbidden;
    sys3(AK_SYS_EXIT, 99, stolen, 0);
}
