/* AutoKernel MMU: Freestanding Ethernet II / ARP / IPv4 / ICMP / UDP + Loopback Stack. */
#include "net_stack.h"
#include "virtio_net.h"
#include "smp.h"

#define ETH_HDR_LEN   14u
#define IPV4_HDR_LEN  20u
#define UDP_HDR_LEN   8u
#define SOCK_Q_CAP    8u

typedef struct {
    uint32_t src_ip;
    uint16_t src_port;
    uint16_t len;
    uint8_t  data[AK_NET_DGRAM_MAX];
} ak_dgram_t;

typedef struct {
    uint8_t    used;
    uint32_t   bound_ip;
    uint16_t   bound_port;
    uint32_t   head;
    uint32_t   tail;
    ak_dgram_t q[SOCK_Q_CAP];
} ak_udp_sock_t;

static ak_spinlock_t g_stack_lock = { 0u };
static ak_spinlock_t g_frame_lock = { 0u };
static ak_udp_sock_t g_socks[AK_NET_MAX_SOCKETS];
static uint8_t       g_rx_scratch[AK_NET_MAX_FRAME];
static uint8_t       g_tx_scratch[ETH_HDR_LEN + IPV4_HDR_LEN + UDP_HDR_LEN + AK_NET_DGRAM_MAX];
static uint8_t       g_icmp_scratch[AK_NET_MAX_FRAME];
static uint16_t      g_ephem_port = 40000u;
static uint16_t      g_ip_id = 1u;

volatile uint64_t g_net_udp_tx = 0ULL;
volatile uint64_t g_net_udp_rx = 0ULL;
volatile uint64_t g_net_loopback_pkts = 0ULL;
volatile uint64_t g_net_arp_replies = 0ULL;

static inline uint16_t rd_be16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static inline uint32_t rd_be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static inline void wr_be16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)(v & 0xffu);
}

static inline void wr_be32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24);
    p[1] = (uint8_t)((v >> 16) & 0xffu);
    p[2] = (uint8_t)((v >> 8) & 0xffu);
    p[3] = (uint8_t)(v & 0xffu);
}

static uint16_t ipv4_checksum(const uint8_t *data, size_t len)
{
    uint32_t sum = 0u;
    for (size_t i = 0; i + 1u < len; i += 2u) {
        sum += ((uint32_t)data[i] << 8) | data[i + 1u];
    }
    if (len & 1u) {
        sum += ((uint32_t)data[len - 1u] << 8);
    }
    while (sum >> 16) {
        sum = (sum & 0xffffu) + (sum >> 16);
    }
    return (uint16_t)(~sum & 0xffffu);
}

void net_stack_init(void)
{
    ak_spin_lock(&g_stack_lock);
    for (size_t i = 0; i < sizeof(g_socks); ++i) ((uint8_t *)g_socks)[i] = 0u;
    g_ephem_port = 40000u;
    g_ip_id = 1u;
    ak_spin_unlock(&g_stack_lock);
}

static void deliver_udp_locked(uint32_t src_ip, uint16_t src_port,
                               uint32_t dst_ip, uint16_t dst_port,
                               const uint8_t *payload, size_t len)
{
    if (len > AK_NET_DGRAM_MAX) len = AK_NET_DGRAM_MAX;
    for (uint32_t i = 0; i < AK_NET_MAX_SOCKETS; ++i) {
        ak_udp_sock_t *s = &g_socks[i];
        if (!s->used || s->bound_port != dst_port) continue;
        if (s->bound_ip != 0u && s->bound_ip != dst_ip) continue;
        if ((s->tail - s->head) >= SOCK_Q_CAP) continue;
        ak_dgram_t *dg = &s->q[s->tail & (SOCK_Q_CAP - 1u)];
        dg->src_ip = src_ip;
        dg->src_port = src_port;
        dg->len = (uint16_t)len;
        for (size_t k = 0; k < len; ++k) dg->data[k] = payload[k];
        s->tail += 1u;
        g_net_udp_rx += 1ULL;
        break;
    }
}

static void handle_arp(const uint8_t *frame, size_t len)
{
    if (len < ETH_HDR_LEN + 28u) return;
    const uint8_t *arp = frame + ETH_HDR_LEN;
    uint16_t oper = rd_be16(arp + 6);
    uint32_t tpa  = rd_be32(arp + 24);
    if (oper != 1u || tpa != AK_NET_GUEST_IP) return;

    uint8_t my_mac[6];
    virtio_net_get_mac(my_mac);
    uint8_t reply[ETH_HDR_LEN + 28u];
    for (int i = 0; i < 6; ++i) {
        reply[i] = frame[6 + i];
        reply[6 + i] = my_mac[i];
    }
    wr_be16(reply + 12, 0x0806u);
    uint8_t *r = reply + ETH_HDR_LEN;
    wr_be16(r + 0, 1u);
    wr_be16(r + 2, 0x0800u);
    r[4] = 6u; r[5] = 4u;
    wr_be16(r + 6, 2u); /* ARP Reply */
    for (int i = 0; i < 6; ++i) r[8 + i] = my_mac[i];
    wr_be32(r + 14, AK_NET_GUEST_IP);
    for (int i = 0; i < 6; ++i) r[18 + i] = arp[8 + i];
    for (int i = 0; i < 4; ++i) r[24 + i] = arp[14 + i];

    if (virtio_net_tx(reply, sizeof(reply)) == AK_OK) {
        __atomic_fetch_add(&g_net_arp_replies, 1ULL, __ATOMIC_RELAXED);
    }
}

void net_stack_poll(void)
{
    if (!virtio_net_is_ready()) return;
    ak_spin_lock(&g_frame_lock);
    uint8_t *frame = g_rx_scratch;
    size_t flen = 0u;
    for (uint32_t budget = 0; budget < 16u; ++budget) {
        if (!virtio_net_rx_poll(frame, AK_NET_MAX_FRAME, &flen)) break;
        if (flen < ETH_HDR_LEN) continue;
        uint16_t etype = rd_be16(frame + 12);
        if (etype == 0x0806u) {
            handle_arp(frame, flen);
            continue;
        }
        if (etype != 0x0800u || flen < ETH_HDR_LEN + IPV4_HDR_LEN) continue;
        const uint8_t *ip = frame + ETH_HDR_LEN;
        if ((ip[0] >> 4) != 4u) continue;
        size_t ihl = (size_t)(ip[0] & 0x0fu) * 4u;
        if (ihl < IPV4_HDR_LEN || ETH_HDR_LEN + ihl > flen) continue;
        if (ipv4_checksum(ip, ihl) != 0u) continue;

        uint8_t proto = ip[9];
        uint32_t src_ip = rd_be32(ip + 12);
        uint32_t dst_ip = rd_be32(ip + 16);
        if (dst_ip != AK_NET_GUEST_IP && dst_ip != 0xffffffffu) continue;

        if (proto == 17u && ETH_HDR_LEN + ihl + UDP_HDR_LEN <= flen) {
            const uint8_t *udp = ip + ihl;
            uint16_t sport = rd_be16(udp + 0);
            uint16_t dport = rd_be16(udp + 2);
            uint16_t ulen  = rd_be16(udp + 4);
            if (ulen >= UDP_HDR_LEN && ETH_HDR_LEN + ihl + ulen <= flen) {
                ak_spin_lock(&g_stack_lock);
                deliver_udp_locked(src_ip, sport, dst_ip, dport,
                                   udp + UDP_HDR_LEN, (size_t)(ulen - UDP_HDR_LEN));
                ak_spin_unlock(&g_stack_lock);
            }
        } else if (proto == 1u && ETH_HDR_LEN + ihl + 8u <= flen) {
            /* ICMP Echo Request -> Reply */
            const uint8_t *icmp = ip + ihl;
            if (icmp[0] == 8u) {
                uint16_t ip_tot = rd_be16(ip + 2);
                if (ip_tot >= ihl + 8u && ETH_HDR_LEN + ip_tot <= flen) {
                    uint8_t my_mac[6];
                    virtio_net_get_mac(my_mac);
                    uint8_t *out = g_icmp_scratch;
                    size_t out_len = ETH_HDR_LEN + ip_tot;
                    for (int i = 0; i < 6; ++i) { out[i] = frame[6 + i]; out[6 + i] = my_mac[i]; }
                    wr_be16(out + 12, 0x0800u);
                    for (size_t k = 0; k < ip_tot; ++k) out[ETH_HDR_LEN + k] = ip[k];
                    wr_be32(out + ETH_HDR_LEN + 12, AK_NET_GUEST_IP);
                    wr_be32(out + ETH_HDR_LEN + 16, src_ip);
                    out[ETH_HDR_LEN + 10] = 0u; out[ETH_HDR_LEN + 11] = 0u;
                    wr_be16(out + ETH_HDR_LEN + 10, ipv4_checksum(out + ETH_HDR_LEN, ihl));
                    uint8_t *oicmp = out + ETH_HDR_LEN + ihl;
                    oicmp[0] = 0u; /* Echo Reply */
                    oicmp[2] = 0u; oicmp[3] = 0u;
                    wr_be16(oicmp + 2, ipv4_checksum(oicmp, ip_tot - ihl));
                    (void)virtio_net_tx(out, out_len);
                }
            }
        }
    }
    ak_spin_unlock(&g_frame_lock);
}

int net_udp_open(void)
{
    ak_spin_lock(&g_stack_lock);
    int idx = -1;
    for (int i = 0; i < (int)AK_NET_MAX_SOCKETS; ++i) {
        if (!g_socks[i].used) {
            for (size_t k = 0; k < sizeof(g_socks[i]); ++k) ((uint8_t *)&g_socks[i])[k] = 0u;
            g_socks[i].used = 1u;
            g_socks[i].bound_port = g_ephem_port++;
            idx = i;
            break;
        }
    }
    ak_spin_unlock(&g_stack_lock);
    return idx;
}

void net_udp_close(int sidx)
{
    if (sidx < 0 || (uint32_t)sidx >= AK_NET_MAX_SOCKETS) return;
    ak_spin_lock(&g_stack_lock);
    g_socks[sidx].used = 0u;
    ak_spin_unlock(&g_stack_lock);
}

ak_status_t net_udp_bind(int sidx, uint32_t ip_host, uint16_t port_host)
{
    if (sidx < 0 || (uint32_t)sidx >= AK_NET_MAX_SOCKETS) return AK_EINVAL;
    ak_spin_lock(&g_stack_lock);
    if (!g_socks[sidx].used) { ak_spin_unlock(&g_stack_lock); return AK_EINVAL; }
    g_socks[sidx].bound_ip = ip_host;
    if (port_host != 0u) g_socks[sidx].bound_port = port_host;
    ak_spin_unlock(&g_stack_lock);
    return AK_OK;
}

ak_status_t net_udp_getsockname(int sidx, uint32_t *ip_out, uint16_t *port_out)
{
    if (sidx < 0 || (uint32_t)sidx >= AK_NET_MAX_SOCKETS) return AK_EINVAL;
    ak_spin_lock(&g_stack_lock);
    if (!g_socks[sidx].used) { ak_spin_unlock(&g_stack_lock); return AK_EINVAL; }
    if (ip_out) *ip_out = g_socks[sidx].bound_ip ? g_socks[sidx].bound_ip : AK_NET_GUEST_IP;
    if (port_out) *port_out = g_socks[sidx].bound_port;
    ak_spin_unlock(&g_stack_lock);
    return AK_OK;
}

int net_udp_readable(int sidx)
{
    if (sidx < 0 || (uint32_t)sidx >= AK_NET_MAX_SOCKETS) return 0;
    net_stack_poll();
    ak_spin_lock(&g_stack_lock);
    int r = (g_socks[sidx].used && g_socks[sidx].tail != g_socks[sidx].head);
    ak_spin_unlock(&g_stack_lock);
    return r;
}

ak_status_t net_udp_sendto(int sidx, uint32_t dst_ip_host, uint16_t dst_port_host,
                           const uint8_t *data, size_t len)
{
    if (sidx < 0 || (uint32_t)sidx >= AK_NET_MAX_SOCKETS || !data || len > AK_NET_DGRAM_MAX) {
        return AK_EINVAL;
    }
    ak_spin_lock(&g_stack_lock);
    if (!g_socks[sidx].used) { ak_spin_unlock(&g_stack_lock); return AK_EINVAL; }
    uint16_t sport = g_socks[sidx].bound_port;

    if (dst_ip_host == AK_NET_LOOPBACK_IP) {
        deliver_udp_locked(AK_NET_LOOPBACK_IP, sport, AK_NET_LOOPBACK_IP, dst_port_host, data, len);
        g_net_loopback_pkts += 1ULL;
        g_net_udp_tx += 1ULL;
        ak_spin_unlock(&g_stack_lock);
        return AK_OK;
    }
    uint16_t ipid = g_ip_id++;
    ak_spin_unlock(&g_stack_lock);

    if (!virtio_net_is_ready()) return AK_EAGAIN;

    uint8_t my_mac[6];
    virtio_net_get_mac(my_mac);
    ak_spin_lock(&g_frame_lock);
    uint8_t *frame = g_tx_scratch;
    size_t ulen = UDP_HDR_LEN + len;
    size_t iplen = IPV4_HDR_LEN + ulen;
    size_t flen = ETH_HDR_LEN + iplen;

    /* Ethernet II Header (broadcast dst MAC for direct peer/hub delivery) */
    for (int i = 0; i < 6; ++i) { frame[i] = 0xffu; frame[6 + i] = my_mac[i]; }
    wr_be16(frame + 12, 0x0800u);

    /* IPv4 Header */
    uint8_t *ip = frame + ETH_HDR_LEN;
    for (size_t i = 0; i < IPV4_HDR_LEN; ++i) ip[i] = 0u;
    ip[0] = 0x45u;
    wr_be16(ip + 2, (uint16_t)iplen);
    wr_be16(ip + 4, ipid);
    ip[8] = 64u;
    ip[9] = 17u; /* UDP */
    wr_be32(ip + 12, AK_NET_GUEST_IP);
    wr_be32(ip + 16, dst_ip_host);
    wr_be16(ip + 10, ipv4_checksum(ip, IPV4_HDR_LEN));

    /* UDP Header + Payload */
    uint8_t *udp = ip + IPV4_HDR_LEN;
    wr_be16(udp + 0, sport);
    wr_be16(udp + 2, dst_port_host);
    wr_be16(udp + 4, (uint16_t)ulen);
    wr_be16(udp + 6, 0u); /* Optional UDP checksum in IPv4 */
    for (size_t k = 0; k < len; ++k) udp[UDP_HDR_LEN + k] = data[k];

    ak_status_t rc = virtio_net_tx(frame, flen);
    ak_spin_unlock(&g_frame_lock);
    if (rc == AK_OK) {
        __atomic_fetch_add(&g_net_udp_tx, 1ULL, __ATOMIC_RELAXED);
    }
    return rc;
}

ak_status_t net_udp_recvfrom(int sidx, uint8_t *buf, size_t cap, size_t *out_len,
                             uint32_t *src_ip_out, uint16_t *src_port_out)
{
    if (sidx < 0 || (uint32_t)sidx >= AK_NET_MAX_SOCKETS || !buf || !out_len) return AK_EINVAL;
    net_stack_poll();
    ak_spin_lock(&g_stack_lock);
    ak_udp_sock_t *s = &g_socks[sidx];
    if (!s->used) { ak_spin_unlock(&g_stack_lock); return AK_EINVAL; }
    if (s->tail == s->head) { ak_spin_unlock(&g_stack_lock); return AK_EAGAIN; }
    ak_dgram_t *dg = &s->q[s->head & (SOCK_Q_CAP - 1u)];
    size_t n = (dg->len < cap) ? dg->len : cap;
    for (size_t k = 0; k < n; ++k) buf[k] = dg->data[k];
    *out_len = n;
    if (src_ip_out) *src_ip_out = dg->src_ip;
    if (src_port_out) *src_port_out = dg->src_port;
    s->head += 1u;
    ak_spin_unlock(&g_stack_lock);
    return AK_OK;
}
