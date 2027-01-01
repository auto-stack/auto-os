/* AutoKernel Core: Unified Cross-Core / Cross-Privilege Message Envelope & Trace ABI.
 *
 * Replaces bespoke packed-integer protocols (such as Tab5 P4 <-> C6 Wi-Fi commands)
 * and unifies kernel diagnostics across MCU UART, Host simulation, and MMU ring traces. */
#ifndef AUTOKERNEL_AK_ABI_H
#define AUTOKERNEL_AK_ABI_H

#include "ak_types.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AK_MSG_MAGIC   0x414bu /* "AK" */
#define AK_ABI_VERSION 1u

typedef enum {
    AK_MSG_EVENT    = 1, /* Asynchronous one-way notification (UI / Sensor / IRQ) */
    AK_MSG_RPC_REQ  = 2, /* Request expecting matching seq reply (e.g., P4 -> C6 Wi-Fi) */
    AK_MSG_RPC_RESP = 3, /* Reply to AK_MSG_RPC_REQ */
    AK_MSG_STREAM   = 4, /* Bulk/fragmented frame (e.g., SDIO2 / VirtIO / DrawList) */
    AK_MSG_TRACE    = 5  /* Kernel telemetry / trace record */
} ak_msg_kind_t;

/* 16-byte fixed wire header usable over shared memory, SDIO2, RPMsg, or MMU IPC. */
typedef struct {
    uint16_t magic;       /* AK_MSG_MAGIC */
    uint8_t  version;     /* AK_ABI_VERSION */
    uint8_t  kind;        /* ak_msg_kind_t */
    uint8_t  src_domain;  /* Sender domain / core ID */
    uint8_t  dst_domain;  /* Receiver domain / core ID */
    uint16_t opcode;      /* Domain-defined command/event opcode */
    uint32_t seq;         /* Monotonic sequence number */
    uint16_t payload_len; /* Payload bytes following this header */
    uint16_t crc16;       /* Optional CRC-16/CCITT over header(crc=0) + payload */
} ak_msg_hdr_t;

_Static_assert(sizeof(ak_msg_hdr_t) == 16, "ak_msg_hdr_t must be 16 bytes");

/* 32-byte unified kernel trace record (MCU + MMU). */
typedef enum {
    AK_TRACE_SWITCH    = 1,
    AK_TRACE_IRQ       = 2,
    AK_TRACE_IPC_SEND  = 3,
    AK_TRACE_IPC_RECV  = 4,
    AK_TRACE_PIP_BOOST = 5,
    AK_TRACE_TIMER     = 6,
    AK_TRACE_SLEEP     = 7,
    AK_TRACE_HOOK      = 8
} ak_trace_kind_t;

typedef struct {
    uint64_t timestamp_ns; /* Monotonic time (or scaled tick) */
    uint16_t kind;         /* ak_trace_kind_t */
    uint16_t cpu_id;       /* Core/hart ID (0 on single-core MCU) */
    uint32_t from_id;      /* Outgoing task / source object ID */
    uint32_t to_id;        /* Incoming task / target object ID */
    int32_t  status;       /* ak_status_t or priority/value */
    uint64_t detail;       /* Extra architectural/domain detail (PC/SP/msg) */
} ak_trace_event_t;

_Static_assert(sizeof(ak_trace_event_t) == 32, "ak_trace_event_t must be 32 bytes");

/* Deterministic CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF), freestanding, zero table. */
static inline uint16_t ak_crc16_ccitt(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xffffu;
    for (size_t i = 0u; i < len; ++i) {
        crc ^= (uint16_t)((uint16_t)data[i] << 8);
        for (int b = 0; b < 8; ++b) {
            if (crc & 0x8000u) {
                crc = (uint16_t)((crc << 1) ^ 0x1021u);
            } else {
                crc = (uint16_t)(crc << 1);
            }
        }
    }
    return crc;
}

static inline bool ak_msg_hdr_valid(const ak_msg_hdr_t *hdr)
{
    return hdr != NULL && hdr->magic == AK_MSG_MAGIC && hdr->version == AK_ABI_VERSION;
}

#ifdef __cplusplus
}
#endif

#endif /* AUTOKERNEL_AK_ABI_H */
