/* Standalone Pure-Linux AArch64 POSIX Probe (`posix_probe.elf`).
 * Uses ONLY standard Linux AArch64 syscalls (openat, fstat, read, write, close,
 * pipe2, dup3, brk, mmap, munmap, clock_gettime, getpid, exit_group) — ZERO AutoKernel syscalls! */
#include <stdint.h>
#include <stddef.h>

#define SYS_DUP3          24
#define SYS_OPENAT        56
#define SYS_CLOSE         57
#define SYS_PIPE2         59
#define SYS_READ          63
#define SYS_WRITE         64
#define SYS_FSTAT         80
#define SYS_EXIT_GROUP    94
#define SYS_CLOCK_GETTIME 113
#define SYS_GETPID        172
#define SYS_BRK           214
#define SYS_MUNMAP        215
#define SYS_MMAP          222

#define AT_FDCWD   (-100LL)
#define PROT_READ  1
#define PROT_WRITE 2
#define PROT_EXEC  4
#define MAP_PRIVATE   0x02
#define MAP_ANONYMOUS 0x20

static inline int64_t lsys6(int64_t nr, int64_t a0, int64_t a1, int64_t a2,
                            int64_t a3, int64_t a4, int64_t a5)
{
    register int64_t x0 __asm__("x0") = a0;
    register int64_t x1 __asm__("x1") = a1;
    register int64_t x2 __asm__("x2") = a2;
    register int64_t x3 __asm__("x3") = a3;
    register int64_t x4 __asm__("x4") = a4;
    register int64_t x5 __asm__("x5") = a5;
    register int64_t x8 __asm__("x8") = nr;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
                     : "memory");
    return x0;
}

static _Noreturn void die(int code)
{
    lsys6(SYS_EXIT_GROUP, code, 0, 0, 0, 0, 0);
    for (;;) {}
}

__attribute__((section(".text.entry")))
void _user_start(void)
{
    /* 1. getpid + clock_gettime */
    if (lsys6(SYS_GETPID, 0, 0, 0, 0, 0, 0) != 4) die(1);
    uint64_t ts[2] = { 0, 0 };
    if (lsys6(SYS_CLOCK_GETTIME, 1, (int64_t)(uintptr_t)ts, 0, 0, 0, 0) != 0) die(2);

    /* 2. openat + fstat + read + close on /etc/autokernel-release */
    int64_t fd = lsys6(SYS_OPENAT, AT_FDCWD, (int64_t)(uintptr_t)"/etc/autokernel-release", 0, 0, 0, 0);
    if (fd < 3) die(3);
    uint8_t st[128];
    if (lsys6(SYS_FSTAT, fd, (int64_t)(uintptr_t)st, 0, 0, 0, 0) != 0) die(4);
    uint64_t fsize = *(uint64_t *)(void *)(st + 48);
    if (fsize < 20) die(5);
    char rbuf[128];
    int64_t n = lsys6(SYS_READ, fd, (int64_t)(uintptr_t)rbuf, (int64_t)sizeof(rbuf), 0, 0, 0);
    if (n != (int64_t)fsize || rbuf[0] != 'A' || rbuf[4] != 'K') die(6);
    if (lsys6(SYS_CLOSE, fd, 0, 0, 0, 0, 0) != 0) die(7);

    /* 3. pipe2 + write + dup3 + close original + read from dup'd fd + close */
    int32_t pfds[2] = { -1, -1 };
    if (lsys6(SYS_PIPE2, (int64_t)(uintptr_t)pfds, 0, 0, 0, 0, 0) != 0) die(8);
    const char *msg = "PIPE-AK05-OK";
    if (lsys6(SYS_WRITE, pfds[1], (int64_t)(uintptr_t)msg, 12, 0, 0, 0) != 12) die(9);
    int64_t dup_r = lsys6(SYS_DUP3, pfds[0], 9, 0, 0, 0, 0);
    if (dup_r != 9) die(10);
    if (lsys6(SYS_CLOSE, pfds[0], 0, 0, 0, 0, 0) != 0) die(11);
    char pbuf[16];
    if (lsys6(SYS_READ, dup_r, (int64_t)(uintptr_t)pbuf, 12, 0, 0, 0) != 12) die(12);
    if (pbuf[0] != 'P' || pbuf[5] != 'A' || pbuf[10] != 'O' || pbuf[11] != 'K') die(13);
    if (lsys6(SYS_CLOSE, dup_r, 0, 0, 0, 0, 0) != 0) die(14);
    if (lsys6(SYS_CLOSE, pfds[1], 0, 0, 0, 0, 0) != 0) die(15);

    /* 4. brk dynamic heap grow (+8 KiB) */
    uint64_t brk0 = (uint64_t)lsys6(SYS_BRK, 0, 0, 0, 0, 0, 0);
    uint64_t brk1 = (uint64_t)lsys6(SYS_BRK, (int64_t)(brk0 + 8192ULL), 0, 0, 0, 0, 0);
    if (brk1 != brk0 + 8192ULL) die(16);
    volatile uint64_t *h0 = (volatile uint64_t *)brk0;
    volatile uint64_t *h1 = (volatile uint64_t *)(brk0 + 4096ULL);
    *h0 = 0xCAFE1111ULL;
    *h1 = 0xCAFE2222ULL;
    if (*h0 != 0xCAFE1111ULL || *h1 != 0xCAFE2222ULL) die(17);

    /* 5. mmap strict W^X negative control -> MUST fail with -EPERM (-1) */
    int64_t bad = lsys6(SYS_MMAP, 0, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (bad != -1) die(18);

    /* 6. mmap 3 anonymous pages (12 KiB), write across all 3 pages, then munmap */
    int64_t map_addr = lsys6(SYS_MMAP, 0, 12288, PROT_READ | PROT_WRITE,
                             MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (map_addr <= 0) die(19);
    volatile uint64_t *m0 = (volatile uint64_t *)(uintptr_t)(map_addr + 0);
    volatile uint64_t *m1 = (volatile uint64_t *)(uintptr_t)(map_addr + 4096);
    volatile uint64_t *m2 = (volatile uint64_t *)(uintptr_t)(map_addr + 8192);
    *m0 = 0x1111ULL; *m1 = 0x2222ULL; *m2 = 0x3333ULL;
    if (*m0 + *m1 + *m2 != 0x6666ULL) die(20);
    if (lsys6(SYS_MUNMAP, map_addr, 12288, 0, 0, 0, 0) != 0) die(21);

    /* 7. Report PASS on stdout and exit cleanly */
    const char *ok = "POSIX_PROBE_OK\n";
    if (lsys6(SYS_WRITE, 1, (int64_t)(uintptr_t)ok, 15, 0, 0, 0) != 15) die(22);
    die(0);
}
