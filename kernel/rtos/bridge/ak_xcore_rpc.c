/* AutoKernel RTOS: Freestanding Cross-Core Framed RPC Implementation (zero libc, zero heap). */
#include "ak_xcore_rpc.h"

static void xcore_zero(void *dst, size_t n)
{
    uint8_t *p = (uint8_t *)dst;
    for (size_t i = 0u; i < n; ++i) {
        p[i] = 0u;
    }
}

static void xcore_copy(void *dst, const void *src, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0u; i < n; ++i) {
        d[i] = s[i];
    }
}

uint16_t ak_xcore_frame_crc(const ak_xcore_frame_t *frame)
{
    if (!frame || frame->hdr.payload_len > AK_XCORE_MAX_PAYLOAD) {
        return 0u;
    }
    uint8_t buf[sizeof(ak_msg_hdr_t) + AK_XCORE_MAX_PAYLOAD];
    ak_msg_hdr_t hdr_copy = frame->hdr;
    hdr_copy.crc16 = 0u;
    xcore_copy(buf, &hdr_copy, sizeof(hdr_copy));
    if (frame->hdr.payload_len > 0u) {
        xcore_copy(buf + sizeof(hdr_copy), frame->payload, frame->hdr.payload_len);
    }
    return ak_crc16_ccitt(buf, sizeof(hdr_copy) + (size_t)frame->hdr.payload_len);
}

bool ak_xcore_frame_verify(const ak_xcore_frame_t *frame)
{
    if (!frame || !ak_msg_hdr_valid(&frame->hdr) || frame->hdr.payload_len > AK_XCORE_MAX_PAYLOAD) {
        return false;
    }
    return ak_xcore_frame_crc(frame) == frame->hdr.crc16;
}

ak_status_t ak_xcore_init(ak_xcore_channel_t *ch, uint8_t local_domain, uint8_t peer_domain)
{
    if (!ch) {
        return AK_EINVAL;
    }
    xcore_zero(ch, sizeof(*ch));
    ch->local_domain = local_domain;
    ch->peer_domain = peer_domain;
    ch->next_seq = 1u;
    ak_status_t r1 = ak_sring_init(&ch->tx_ring, ch->tx_sqe_buf, AK_XCORE_RING_CAP);
    ak_status_t r2 = ak_cring_init(&ch->rx_ring, ch->rx_cqe_buf, AK_XCORE_RING_CAP);
    return (r1 == AK_OK && r2 == AK_OK) ? AK_OK : AK_EINVAL;
}

ak_status_t ak_xcore_send_req(ak_xcore_channel_t *ch,
                              uint16_t opcode,
                              const void *payload,
                              uint16_t payload_len,
                              uint32_t *out_seq)
{
    if (!ch || payload_len > AK_XCORE_MAX_PAYLOAD || (payload_len > 0u && !payload)) {
        return AK_EINVAL;
    }
    if (ak_sring_len(&ch->tx_ring) >= AK_XCORE_RING_CAP) {
        return AK_EFULL;
    }
    uint32_t slot = ch->tx_ring.tail & ch->tx_ring.mask;
    uint32_t seq = ch->next_seq++;
    ak_xcore_frame_t *f = &ch->tx_frames[slot];
    xcore_zero(f, sizeof(*f));
    f->hdr.magic = AK_MSG_MAGIC;
    f->hdr.version = AK_ABI_VERSION;
    f->hdr.kind = (uint8_t)AK_MSG_RPC_REQ;
    f->hdr.src_domain = ch->local_domain;
    f->hdr.dst_domain = ch->peer_domain;
    f->hdr.opcode = opcode;
    f->hdr.seq = seq;
    f->hdr.payload_len = payload_len;
    if (payload_len > 0u) {
        xcore_copy(f->payload, payload, payload_len);
    }
    f->hdr.crc16 = ak_xcore_frame_crc(f);

    ak_sqe_t sqe = {
        .opcode = opcode,
        .flags = 0u,
        .user_tag = seq,
        .target = ak_cap_make((uint16_t)slot, 1u, AK_OBJ_RING, ch->peer_domain, AK_RIGHT_WRITE),
        .arg0 = (uint64_t)slot,
        .arg1 = (uint64_t)payload_len,
    };
    ak_status_t rc = ak_sring_push(&ch->tx_ring, &sqe);
    if (rc == AK_OK) {
        ch->tx_sent += 1u;
        if (out_seq) {
            *out_seq = seq;
        }
    }
    return rc;
}

ak_status_t ak_xcore_recv_req(ak_xcore_channel_t *ch, ak_xcore_frame_t *out_frame)
{
    if (!ch || !out_frame) {
        return AK_EINVAL;
    }
    ak_sqe_t sqe;
    ak_status_t rc = ak_sring_pop(&ch->tx_ring, &sqe);
    if (rc != AK_OK) {
        return rc;
    }
    uint32_t slot = (uint32_t)(sqe.arg0 & ch->tx_ring.mask);
    const ak_xcore_frame_t *src = &ch->tx_frames[slot];
    if (!ak_xcore_frame_verify(src)) {
        ch->crc_errors += 1u;
        return AK_EFAULT;
    }
    *out_frame = *src;
    ch->tx_delivered += 1u;
    return AK_OK;
}

ak_status_t ak_xcore_send_resp(ak_xcore_channel_t *ch,
                               uint16_t opcode,
                               uint32_t req_seq,
                               ak_status_t status,
                               const void *payload,
                               uint16_t payload_len)
{
    if (!ch || payload_len > AK_XCORE_MAX_PAYLOAD || (payload_len > 0u && !payload)) {
        return AK_EINVAL;
    }
    if (ak_cring_is_full(&ch->rx_ring)) {
        return AK_EFULL;
    }
    uint32_t slot = ch->rx_ring.tail & ch->rx_ring.mask;
    ak_xcore_frame_t *f = &ch->rx_frames[slot];
    xcore_zero(f, sizeof(*f));
    f->hdr.magic = AK_MSG_MAGIC;
    f->hdr.version = AK_ABI_VERSION;
    f->hdr.kind = (uint8_t)AK_MSG_RPC_RESP;
    f->hdr.src_domain = ch->peer_domain;
    f->hdr.dst_domain = ch->local_domain;
    f->hdr.opcode = opcode;
    f->hdr.seq = req_seq;
    f->hdr.payload_len = payload_len;
    if (payload_len > 0u) {
        xcore_copy(f->payload, payload, payload_len);
    }
    f->hdr.crc16 = ak_xcore_frame_crc(f);

    ak_cqe_t cqe = {
        .user_tag = req_seq,
        .status = (int32_t)status,
        .source_kind = (uint16_t)AK_OBJ_RING,
        .flags = AK_CQE_FLAG_NONE,
        .source_id = (uint32_t)ch->peer_domain,
        .value0 = (uint64_t)slot,
        .value1 = (uint64_t)payload_len,
    };
    return ak_cring_push(&ch->rx_ring, &cqe);
}

ak_status_t ak_xcore_recv_resp(ak_xcore_channel_t *ch,
                               ak_xcore_frame_t *out_frame,
                               ak_status_t *out_status)
{
    if (!ch || !out_frame) {
        return AK_EINVAL;
    }
    ak_cqe_t cqe;
    ak_status_t rc = ak_cring_pop(&ch->rx_ring, &cqe);
    if (rc != AK_OK) {
        return rc;
    }
    uint32_t slot = (uint32_t)(cqe.value0 & ch->rx_ring.mask);
    const ak_xcore_frame_t *src = &ch->rx_frames[slot];
    if (!ak_xcore_frame_verify(src)) {
        ch->crc_errors += 1u;
        return AK_EFAULT;
    }
    *out_frame = *src;
    if (out_status) {
        *out_status = (ak_status_t)cqe.status;
    }
    ch->rx_completed += 1u;
    return AK_OK;
}
