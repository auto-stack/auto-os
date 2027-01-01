/* Self-Contained EL0 User-Space Programs (compiled to dedicated 4 KiB pages).
 *
 * CRITICAL: Zero kernel symbol accesses, zero GOT relocations — pure PC-relative
 * instructions + `svc #0` syscalls! Mapped at user VA 0x1000_0000 with W^X + PXN. */
#include <stdint.h>
#include "syscall.h"
#include "autokernel/ak_types.h"
#include "mmu.h"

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

/* ==================== Domain 1 ("alpha"): Trusted Survivor ====================
 * CSpace layout:
 *   slot 0: RW capability to Domain 2's Completion Ring
 *   slot 1: Read-Only attenuated capability to Domain 2's Completion Ring (MUST fail send!) */
__attribute__((section(".user_alpha"), noinline))
void user_alpha_entry(uint64_t domain_id)
{
    volatile uint64_t *priv = (volatile uint64_t *)AK_USER_DATA_VA;
    volatile uint64_t *secret = (volatile uint64_t *)AK_USER_SECRET_VA;

    /* 1. Verify own private page & secret page mapping */
    if (*priv != (0xD0000000ULL | domain_id) || *secret != 0xA070C0DE0001CAFEULL) {
        sys3(AK_SYS_EXIT, 11, 0, 0);
    }

    /* 2. Negative control: attenuated RO cap (slot 1) MUST fail with AK_EPERM (-5) */
    if (sys3(AK_SYS_IPC_SEND, 1, 123, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 12, 0, 0);
    }

    /* 3. Negative control: Kernel-Auto IPC filter hook MUST deny payload 999 -> AK_EPERM (-5) */
    if (sys3(AK_SYS_IPC_SEND, 0, 999, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 13, 0, 0);
    }

    /* 4. Valid capability send: payload 77 -> hook rewrites to 770 in Domain 2's Completion Ring */
    if (sys3(AK_SYS_IPC_SEND, 0, 77, 0xBEEF) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 14, 0, 0);
    }
    sys3(AK_SYS_LOG, 1, 77, *secret);

    /* 5. Yield to let Domain 2 run, reply 888, and trigger its intentional MMU fault! */
    sys3(AK_SYS_YIELD, 0, 0, 0);

    /* 6. After Domain 2 crashed & was revoked, send on slot 0 MUST now return AK_EREVOKED (-10)! */
    if (sys3(AK_SYS_IPC_SEND, 0, 55, 0) != (int64_t)AK_EREVOKED) {
        sys3(AK_SYS_EXIT, 15, 0, 0);
    }

    /* 7. Test Kernel-Auto IDLE_ENTER hook: 1 ms sleep denied (AK_EPERM), 15 ms sleep allowed (real WFI!) */
    if (sys3(AK_SYS_SLEEP_NS, 1000000ULL, 0, 0) != (int64_t)AK_EPERM) {
        sys3(AK_SYS_EXIT, 16, 0, 0);
    }
    uint64_t t0 = (uint64_t)sys3(AK_SYS_TIME_NS, 0, 0, 0);
    if (sys3(AK_SYS_SLEEP_NS, 15000000ULL, 0, 0) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 17, 0, 0);
    }
    uint64_t t1 = (uint64_t)sys3(AK_SYS_TIME_NS, 0, 0, 0);
    if (t1 <= t0) {
        sys3(AK_SYS_EXIT, 18, 0, 0);
    }

    /* 8. Pop Domain 2's reply (888) from our own Completion Ring & confirm secret intact */
    uint64_t src = 0, v0 = 0, v1 = 0;
    if (sys_poll(&src, &v0, &v1) != (int64_t)AK_OK || src != 2 || v0 != 888 || v1 != 770) {
        sys3(AK_SYS_EXIT, 19, v0, v1);
    }
    if (*secret != 0xA070C0DE0001CAFEULL) {
        sys3(AK_SYS_EXIT, 20, 0, 0);
    }

    sys3(AK_SYS_LOG, 2, v0, t1 - t0);
    sys3(AK_SYS_EXIT, 0, 0, 0);
}

/* ==================== Domain 2 ("rogue"): Fault Isolation Proof ====================
 * CSpace layout:
 *   slot 0: RW capability to Domain 1's Completion Ring */
__attribute__((section(".user_rogue"), noinline))
void user_rogue_entry(uint64_t domain_id)
{
    volatile uint64_t *priv = (volatile uint64_t *)AK_USER_DATA_VA;
    if (*priv != (0xD0000000ULL | domain_id)) {
        sys3(AK_SYS_EXIT, 21, 0, 0);
    }

    /* 1. Receive Domain 1's rewritten message (770) from our Completion Ring */
    uint64_t src = 0, v0 = 0, v1 = 0;
    if (sys_poll(&src, &v0, &v1) != (int64_t)AK_OK || src != 1 || v0 != 770 || v1 != 0xBEEF) {
        sys3(AK_SYS_EXIT, 22, v0, v1);
    }

    /* 2. Reply 888 (echoing received 770) back to Domain 1's Completion Ring */
    if (sys3(AK_SYS_IPC_SEND, 0, 888, v0) != (int64_t)AK_OK) {
        sys3(AK_SYS_EXIT, 23, 0, 0);
    }
    sys3(AK_SYS_LOG, 9, v0, 888);

    /* 3. INTENTIONAL MEMORY ISOLATION ATTACK: read Domain 1's unmapped secret page 0x2000_0000!
     * ARM64 hardware MMU MUST raise EL0 Data Abort (EC=0x24, FAR=0x2000_0000). */
    volatile uint64_t *forbidden = (volatile uint64_t *)AK_USER_SECRET_VA;
    uint64_t stolen = *forbidden;

    /* Must NEVER reach here! */
    sys3(AK_SYS_EXIT, 99, stolen, 0);
}
