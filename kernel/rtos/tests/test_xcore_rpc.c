/* Host Unit Tests for AK-02 Cross-Core Framed RPC (`ak_xcore_rpc.c` over `ak_msg_hdr_t` + `ak_ring`). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ak_xcore_rpc.h"

#define CHECK(c, m) do { \
    if (!(c)) { \
        fprintf(stderr, "XCORE_RPC FAIL line=%d: %s\n", __LINE__, m); \
        exit(1); \
    } \
} while (0)

int main(void)
{
    ak_xcore_channel_t ch;
    CHECK(ak_xcore_init(&ch, 1u, 2u) == AK_OK, "init P4(1)->C6(2)");

    /* 1. Framed Wi-Fi SSID credential request + response round-trip */
    const char *ssid = "AutoOS-Lab-5G";
    uint32_t seq1 = 0u;
    CHECK(ak_xcore_send_req(&ch, 8u, ssid, (uint16_t)strlen(ssid), &seq1) == AK_OK && seq1 == 1u,
          "send framed SSID req");

    ak_xcore_frame_t rx_req;
    CHECK(ak_xcore_recv_req(&ch, &rx_req) == AK_OK, "recv & CRC-verify req");
    CHECK(rx_req.hdr.src_domain == 1u && rx_req.hdr.dst_domain == 2u && rx_req.hdr.opcode == 8u &&
          rx_req.hdr.seq == seq1 && rx_req.hdr.payload_len == strlen(ssid), "req header intact");
    CHECK(memcmp(rx_req.payload, ssid, strlen(ssid)) == 0, "SSID payload intact");

    const char *ip = "192.168.5.105";
    CHECK(ak_xcore_send_resp(&ch, 8u, seq1, AK_OK, ip, (uint16_t)strlen(ip)) == AK_OK, "send resp");
    ak_xcore_frame_t rx_resp;
    ak_status_t st = AK_EINVAL;
    CHECK(ak_xcore_recv_resp(&ch, &rx_resp, &st) == AK_OK && st == AK_OK, "recv & CRC-verify resp");
    CHECK(rx_resp.hdr.seq == seq1 && memcmp(rx_resp.payload, ip, strlen(ip)) == 0, "resp payload intact");

    /* 2. Single-bit corruption negative control -> MUST fail CRC-16 with AK_EFAULT! */
    uint32_t seq2 = 0u;
    CHECK(ak_xcore_send_req(&ch, 4u, "secret-pass", 11u, &seq2) == AK_OK, "send second req");
    uint32_t corrupt_slot = (ch.tx_ring.tail - 1u) & ch.tx_ring.mask;
    ch.tx_frames[corrupt_slot].payload[3] ^= 0x01u; /* flip 1 bit in transit! */
    CHECK(ak_xcore_recv_req(&ch, &rx_req) == AK_EFAULT && ch.crc_errors == 1u,
          "1-bit corruption caught by CRC-16");

    /* 3. Ring capacity & oversize payload boundary checks */
    CHECK(ak_xcore_send_req(&ch, 1u, "x", AK_XCORE_MAX_PAYLOAD + 1u, NULL) == AK_EINVAL,
          "oversize payload rejected");
    for (uint32_t i = 0u; i < AK_XCORE_RING_CAP; ++i) {
        CHECK(ak_xcore_send_req(&ch, 3u, NULL, 0u, NULL) == AK_OK, "fill tx ring");
    }
    CHECK(ak_xcore_send_req(&ch, 3u, NULL, 0u, NULL) == AK_EFULL, "tx ring full returns AK_EFULL");

    printf("XCORE_RPC_PASS tx_sent=%u delivered=%u resp_ok=%u crc_caught=%u\n",
           (unsigned)ch.tx_sent, (unsigned)ch.tx_delivered,
           (unsigned)ch.rx_completed, (unsigned)ch.crc_errors);
    return 0;
}
