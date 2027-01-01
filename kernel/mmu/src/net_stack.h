/* AutoKernel MMU: Freestanding Ethernet II / ARP / IPv4 / ICMP / UDP + Loopback Socket Stack. */
#ifndef AUTOKERNEL_MMU_NET_STACK_H
#define AUTOKERNEL_MMU_NET_STACK_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"

#define AK_NET_GUEST_IP    0x0A00020Fu /* 10.0.2.15 */
#define AK_NET_LOOPBACK_IP 0x7F000001u /* 127.0.0.1 */
#define AK_NET_MAX_SOCKETS 8u
#define AK_NET_DGRAM_MAX   512u

void        net_stack_init(void);
void        net_stack_poll(void);
int         net_udp_open(void);
void        net_udp_close(int sidx);
ak_status_t net_udp_bind(int sidx, uint32_t ip_host, uint16_t port_host);
ak_status_t net_udp_getsockname(int sidx, uint32_t *ip_out, uint16_t *port_out);
int         net_udp_readable(int sidx);
ak_status_t net_udp_sendto(int sidx, uint32_t dst_ip_host, uint16_t dst_port_host,
                           const uint8_t *data, size_t len);
ak_status_t net_udp_recvfrom(int sidx, uint8_t *buf, size_t cap, size_t *out_len,
                             uint32_t *src_ip_out, uint16_t *src_port_out);

extern volatile uint64_t g_net_udp_tx;
extern volatile uint64_t g_net_udp_rx;
extern volatile uint64_t g_net_loopback_pkts;
extern volatile uint64_t g_net_arp_replies;

#endif /* AUTOKERNEL_MMU_NET_STACK_H */
