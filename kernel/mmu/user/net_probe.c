/* Standalone AArch64 Linux Socket Probe for AK-09 (`/bin/net_probe`):
 *  1. Loopback UDP (`127.0.0.1:9001 -> 127.0.0.1:9002`): socket, bind, getsockname, sendto, ppoll, recvfrom
 *  2. Real VirtIO-MMIO v2 Ethernet/IPv4/UDP round-trip (`10.0.2.15:8888 <-> 10.0.2.2:7777`):
 *     sends "AK_NET_PING" over virtio-net-device -> receives "AK_NET_PONG" from live host peer! */
#include <stdint.h>
#include <stddef.h>

#define SYS_CLOSE       57
#define SYS_WRITE       64
#define SYS_PPOLL       73
#define SYS_EXIT_GROUP  94
#define SYS_SCHED_YIELD 124
#define SYS_SOCKET      198
#define SYS_BIND        200
#define SYS_GETSOCKNAME 204
#define SYS_SENDTO      206
#define SYS_RECVFROM    207

#define AF_INET     2
#define SOCK_DGRAM  2
#define POLLIN      1
#define MSG_DONTWAIT 0x40

typedef struct {
    uint16_t sin_family;
    uint16_t sin_port;
    uint32_t sin_addr;
    uint8_t  sin_zero[8];
} sockaddr_in_t;

typedef struct {
    int32_t fd;
    int16_t events;
    int16_t revents;
} pollfd_t;

static inline uint16_t htons16(uint16_t x) { return (uint16_t)((x << 8) | (x >> 8)); }
static inline uint32_t htonl32(uint32_t x)
{
    return ((x & 0xffu) << 24) | ((x & 0xff00u) << 8) | ((x >> 8) & 0xff00u) | ((x >> 24) & 0xffu);
}

static inline int64_t lsys6(int64_t nr, int64_t a0, int64_t a1, int64_t a2, int64_t a3, int64_t a4, int64_t a5)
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

static int mem_eq(const void *a, const void *b, size_t n)
{
    const uint8_t *x = (const uint8_t *)a, *y = (const uint8_t *)b;
    for (size_t i = 0; i < n; ++i) if (x[i] != y[i]) return 0;
    return 1;
}

__attribute__((section(".text.entry")))
void _user_start(void)
{
    /* 1. Loopback UDP test (127.0.0.1:9001 -> 127.0.0.1:9002) */
    int64_t s1 = lsys6(SYS_SOCKET, AF_INET, SOCK_DGRAM, 0, 0, 0, 0);
    int64_t s2 = lsys6(SYS_SOCKET, AF_INET, SOCK_DGRAM, 0, 0, 0, 0);
    if (s1 < 3 || s2 < 3) die(91);

    sockaddr_in_t a1 = { .sin_family = AF_INET, .sin_port = htons16(9001), .sin_addr = htonl32(0x7F000001u) };
    sockaddr_in_t a2 = { .sin_family = AF_INET, .sin_port = htons16(9002), .sin_addr = htonl32(0x7F000001u) };
    if (lsys6(SYS_BIND, s1, (int64_t)(uintptr_t)&a1, sizeof(a1), 0, 0, 0) != 0) die(92);
    if (lsys6(SYS_BIND, s2, (int64_t)(uintptr_t)&a2, sizeof(a2), 0, 0, 0) != 0) die(93);

    sockaddr_in_t got_name = {0};
    uint32_t namelen = sizeof(got_name);
    if (lsys6(SYS_GETSOCKNAME, s2, (int64_t)(uintptr_t)&got_name, (int64_t)(uintptr_t)&namelen, 0, 0, 0) != 0) die(94);
    if (got_name.sin_port != htons16(9002)) die(95);

    static const char LO_MSG[] = "AK_LO_OK";
    if (lsys6(SYS_SENDTO, s1, (int64_t)(uintptr_t)LO_MSG, 8, 0, (int64_t)(uintptr_t)&a2, sizeof(a2)) != 8) die(96);

    pollfd_t pfd = { .fd = (int32_t)s2, .events = POLLIN, .revents = 0 };
    if (lsys6(SYS_PPOLL, (int64_t)(uintptr_t)&pfd, 1, 0, 0, 0, 0) != 1 || !(pfd.revents & POLLIN)) die(97);

    char rbuf[64];
    sockaddr_in_t from = {0};
    uint32_t fromlen = sizeof(from);
    int64_t rn = lsys6(SYS_RECVFROM, s2, (int64_t)(uintptr_t)rbuf, sizeof(rbuf), MSG_DONTWAIT,
                       (int64_t)(uintptr_t)&from, (int64_t)(uintptr_t)&fromlen);
    if (rn != 8 || !mem_eq(rbuf, LO_MSG, 8) || from.sin_port != htons16(9001)) die(98);
    (void)lsys6(SYS_CLOSE, s1, 0, 0, 0, 0, 0);
    (void)lsys6(SYS_CLOSE, s2, 0, 0, 0, 0, 0);

    /* 2. Real VirtIO-MMIO v2 Ethernet/IPv4/UDP round-trip (10.0.2.15:8888 <-> 10.0.2.2:7777) */
    int64_t ns = lsys6(SYS_SOCKET, AF_INET, SOCK_DGRAM, 0, 0, 0, 0);
    if (ns < 3) die(99);
    sockaddr_in_t local = { .sin_family = AF_INET, .sin_port = htons16(8888), .sin_addr = 0u };
    sockaddr_in_t peer  = { .sin_family = AF_INET, .sin_port = htons16(7777), .sin_addr = htonl32(0x0A000202u) };
    if (lsys6(SYS_BIND, ns, (int64_t)(uintptr_t)&local, sizeof(local), 0, 0, 0) != 0) die(100);

    static const char PING[] = "AK_NET_PING";
    static const char PONG[] = "AK_NET_PONG";
    int got_pong = 0;
    for (int attempt = 0; attempt < 20 && !got_pong; ++attempt) {
        if (lsys6(SYS_SENDTO, ns, (int64_t)(uintptr_t)PING, 11, 0, (int64_t)(uintptr_t)&peer, sizeof(peer)) != 11) {
            die(101);
        }
        for (int tries = 0; tries < 50000; ++tries) {
            fromlen = sizeof(from);
            rn = lsys6(SYS_RECVFROM, ns, (int64_t)(uintptr_t)rbuf, sizeof(rbuf), MSG_DONTWAIT,
                       (int64_t)(uintptr_t)&from, (int64_t)(uintptr_t)&fromlen);
            if (rn == 11 && mem_eq(rbuf, PONG, 11) &&
                from.sin_addr == htonl32(0x0A000202u) && from.sin_port == htons16(7777)) {
                got_pong = 1;
                break;
            }
            lsys6(SYS_SCHED_YIELD, 0, 0, 0, 0, 0, 0);
        }
    }
    (void)lsys6(SYS_CLOSE, ns, 0, 0, 0, 0, 0);
    if (!got_pong) die(102);

    static const char OK[] = "VIRTIO_NET_UDP_OK\n";
    if (lsys6(SYS_WRITE, 1, (int64_t)(uintptr_t)OK, 18, 0, 0, 0) != 18) die(103);
    die(0);
}
