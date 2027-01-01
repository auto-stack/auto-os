/* AutoKernel RTOS: Freestanding Cross-Core Framed RPC Channel (closes Audit Gap G-06).
 *
 * Built directly on `kernel/core/` primitives:
 *  - `ak_msg_hdr_t` (16 B wire envelope + CRC-16/CCITT integrity verification)
 *  - `ak_sring_t` (bounded TX request ring)
 *  - `ak_cring_t` (bounded RX completion ring)
 *  - Zero-heap static payload slot pool for variable-length strings/structs
 *    (e.g., ESP32-P4 <-> ESP32-C6 SDIO2 Wi-Fi credentials, Watch SoC <-> MCU RPMsg). */
#ifndef AUTOKERNEL_RTOS_XCORE_RPC_H
#define AUTOKERNEL_RTOS_XCORE_RPC_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"
#include "autokernel/ak_ring.h"
#include "autokernel/ak_abi.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AK_XCORE_RING_CAP    8u
#define AK_XCORE_MAX_PAYLOAD 96u

typedef struct {
    ak_msg_hdr_t hdr;
    uint8_t      payload[AK_XCORE_MAX_PAYLOAD];
} ak_xcore_frame_t;

typedef struct {
    uint8_t          local_domain;
    uint8_t          peer_domain;
    uint32_t         next_seq;
    ak_sqe_t         tx_sqe_buf[AK_XCORE_RING_CAP];
    ak_sring_t       tx_ring;
    ak_cqe_t         rx_cqe_buf[AK_XCORE_RING_CAP];
    ak_cring_t       rx_ring;
    ak_xcore_frame_t tx_frames[AK_XCORE_RING_CAP];
    ak_xcore_frame_t rx_frames[AK_XCORE_RING_CAP];
    uint32_t         tx_sent;
    uint32_t         tx_delivered;
    uint32_t         rx_completed;
    uint32_t         crc_errors;
} ak_xcore_channel_t;

ak_status_t ak_xcore_init(ak_xcore_channel_t *ch, uint8_t local_domain, uint8_t peer_domain);

/* Pack a CRC-16 protected request frame into TX Submission Ring. */
ak_status_t ak_xcore_send_req(ak_xcore_channel_t *ch,
                              uint16_t opcode,
                              const void *payload,
                              uint16_t payload_len,
                              uint32_t *out_seq);

/* Pop and CRC-verify the next pending request frame on the peer/handler side. */
ak_status_t ak_xcore_recv_req(ak_xcore_channel_t *ch, ak_xcore_frame_t *out_frame);

/* Post a CRC-16 protected response frame into RX Completion Ring. */
ak_status_t ak_xcore_send_resp(ak_xcore_channel_t *ch,
                               uint16_t opcode,
                               uint32_t req_seq,
                               ak_status_t status,
                               const void *payload,
                               uint16_t payload_len);

/* Pop and CRC-verify a completed response frame. */
ak_status_t ak_xcore_recv_resp(ak_xcore_channel_t *ch,
                               ak_xcore_frame_t *out_frame,
                               ak_status_t *out_status);

/* Compute/verify CRC-16 over header(crc16=0) + payload bytes. */
uint16_t    ak_xcore_frame_crc(const ak_xcore_frame_t *frame);
bool        ak_xcore_frame_verify(const ak_xcore_frame_t *frame);

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_RTOS_XCORE_RPC_H */
