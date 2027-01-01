/* AutoKernel MMU ARM64: Modern VirtIO-MMIO v2 Network Driver (`virtio-net-device`). */
#ifndef AUTOKERNEL_MMU_VIRTIO_NET_H
#define AUTOKERNEL_MMU_VIRTIO_NET_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"

#define AK_NET_MAX_FRAME 1518u

ak_status_t virtio_net_init(void);
int         virtio_net_is_ready(void);
void        virtio_net_get_mac(uint8_t mac_out[6]);
ak_status_t virtio_net_tx(const uint8_t *eth_frame, size_t len);
int         virtio_net_rx_poll(uint8_t *eth_out, size_t cap, size_t *out_len);

extern volatile uint64_t g_net_tx_frames;
extern volatile uint64_t g_net_rx_frames;

#endif /* AUTOKERNEL_MMU_VIRTIO_NET_H */
