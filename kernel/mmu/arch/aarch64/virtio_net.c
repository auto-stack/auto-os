/* AutoKernel MMU ARM64: Modern VirtIO-MMIO v2 Network Driver (`virtio-net-device`, dev_id=1). */
#include "virtio_net.h"
#include "gicv3.h"
#include "smp.h"
#include "uart.h"

#define VIRTIO_MMIO_BASE   0x0a000000ULL
#define VIRTIO_MMIO_STRIDE 0x200ULL
#define VIRTIO_MMIO_SLOTS  32u
#define VIRTIO_MAGIC       0x74726976u
#define VIRTIO_DEV_NET     1u

#define V_MAGIC         0x000u
#define V_VERSION       0x004u
#define V_DEVICE_ID     0x008u
#define V_DEV_FEAT      0x010u
#define V_DEV_FEAT_SEL  0x014u
#define V_DRV_FEAT      0x020u
#define V_DRV_FEAT_SEL  0x024u
#define V_QUEUE_SEL     0x030u
#define V_QUEUE_NUM_MAX 0x034u
#define V_QUEUE_NUM     0x038u
#define V_QUEUE_READY   0x044u
#define V_QUEUE_NOTIFY  0x050u
#define V_INT_STATUS    0x060u
#define V_INT_ACK       0x064u
#define V_STATUS        0x070u
#define V_Q_DESC_LO     0x080u
#define V_Q_DESC_HI     0x084u
#define V_Q_AVAIL_LO    0x090u
#define V_Q_AVAIL_HI    0x094u
#define V_Q_USED_LO     0x0a0u
#define V_Q_USED_HI     0x0a4u
#define V_CONFIG        0x100u

#define V_STAT_ACK        1u
#define V_STAT_DRIVER     2u
#define V_STAT_DRIVER_OK  4u
#define V_STAT_FEAT_OK    8u

#define VIRTQ_DESC_F_WRITE 2u
#define NET_QSIZE          16u
#define NET_HDR_LEN        12u
#define NET_BUF_SIZE       1536u

typedef struct {
    uint64_t addr;
    uint32_t len;
    uint16_t flags;
    uint16_t next;
} __attribute__((packed)) vq_desc_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    uint16_t ring[NET_QSIZE];
    uint16_t used_event;
} __attribute__((packed)) vq_avail_t;

typedef struct {
    uint32_t id;
    uint32_t len;
} __attribute__((packed)) vq_used_elem_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    vq_used_elem_t ring[NET_QSIZE];
    uint16_t avail_event;
} __attribute__((packed)) vq_used_t;

static ak_spinlock_t g_net_lock = { 0u };
static uint64_t g_net_base = 0ULL;
static int      g_net_ready = 0;
static uint8_t  g_mac[6] = { 0x52, 0x54, 0x00, 0x12, 0x34, 0x56 };

/* Queue 0: RX */
static vq_desc_t  g_rx_desc[NET_QSIZE] __attribute__((aligned(4096)));
static vq_avail_t g_rx_avail           __attribute__((aligned(4096)));
static vq_used_t  g_rx_used            __attribute__((aligned(4096)));
static uint8_t    g_rx_bufs[NET_QSIZE][NET_BUF_SIZE] __attribute__((aligned(4096)));
static uint16_t   g_rx_last_used = 0u;

/* Queue 1: TX */
static vq_desc_t  g_tx_desc[NET_QSIZE] __attribute__((aligned(4096)));
static vq_avail_t g_tx_avail           __attribute__((aligned(4096)));
static vq_used_t  g_tx_used            __attribute__((aligned(4096)));
static uint8_t    g_tx_buf[NET_BUF_SIZE] __attribute__((aligned(64)));
static uint16_t   g_tx_last_used = 0u;

volatile uint64_t g_net_tx_frames = 0ULL;
volatile uint64_t g_net_rx_frames = 0ULL;

static inline uint32_t nreg_r(uint32_t off)
{
    return *(volatile uint32_t *)(uintptr_t)(g_net_base + off);
}

static inline void nreg_w(uint32_t off, uint32_t val)
{
    *(volatile uint32_t *)(uintptr_t)(g_net_base + off) = val;
}

static ak_status_t setup_queue(uint32_t qidx, void *desc, void *avail, void *used)
{
    nreg_w(V_QUEUE_SEL, qidx);
    uint32_t qmax = nreg_r(V_QUEUE_NUM_MAX);
    if (qmax < NET_QSIZE) return AK_EINVAL;
    nreg_w(V_QUEUE_NUM, NET_QSIZE);
    uint64_t d = (uint64_t)(uintptr_t)desc;
    uint64_t a = (uint64_t)(uintptr_t)avail;
    uint64_t u = (uint64_t)(uintptr_t)used;
    nreg_w(V_Q_DESC_LO,  (uint32_t)(d & 0xffffffffULL));
    nreg_w(V_Q_DESC_HI,  (uint32_t)(d >> 32));
    nreg_w(V_Q_AVAIL_LO, (uint32_t)(a & 0xffffffffULL));
    nreg_w(V_Q_AVAIL_HI, (uint32_t)(a >> 32));
    nreg_w(V_Q_USED_LO,  (uint32_t)(u & 0xffffffffULL));
    nreg_w(V_Q_USED_HI,  (uint32_t)(u >> 32));
    nreg_w(V_QUEUE_READY, 1u);
    return AK_OK;
}

ak_status_t virtio_net_init(void)
{
    g_net_base = 0ULL;
    g_net_ready = 0;
    for (uint32_t i = 0; i < VIRTIO_MMIO_SLOTS; ++i) {
        uint64_t cand = VIRTIO_MMIO_BASE + (uint64_t)i * VIRTIO_MMIO_STRIDE;
        uint32_t magic = *(volatile uint32_t *)(uintptr_t)(cand + V_MAGIC);
        uint32_t ver   = *(volatile uint32_t *)(uintptr_t)(cand + V_VERSION);
        uint32_t dev   = *(volatile uint32_t *)(uintptr_t)(cand + V_DEVICE_ID);
        if (magic == VIRTIO_MAGIC && ver == 2u && dev == VIRTIO_DEV_NET) {
            g_net_base = cand;
            break;
        }
    }
    if (!g_net_base) return AK_EINVAL;

    nreg_w(V_STATUS, 0u);
    uint32_t st = V_STAT_ACK | V_STAT_DRIVER;
    nreg_w(V_STATUS, st);

    nreg_w(V_DEV_FEAT_SEL, 0u);
    uint32_t feat0 = nreg_r(V_DEV_FEAT);
    nreg_w(V_DRV_FEAT_SEL, 0u);
    nreg_w(V_DRV_FEAT, feat0 & (1u << 5)); /* VIRTIO_NET_F_MAC only */

    nreg_w(V_DEV_FEAT_SEL, 1u);
    uint32_t feat1 = nreg_r(V_DEV_FEAT);
    nreg_w(V_DRV_FEAT_SEL, 1u);
    nreg_w(V_DRV_FEAT, feat1 & 1u); /* VIRTIO_F_VERSION_1 */

    st |= V_STAT_FEAT_OK;
    nreg_w(V_STATUS, st);
    if ((nreg_r(V_STATUS) & V_STAT_FEAT_OK) == 0u) return AK_EFAULT;

    if (feat0 & (1u << 5)) {
        for (uint32_t i = 0; i < 6u; ++i) {
            g_mac[i] = *(volatile uint8_t *)(uintptr_t)(g_net_base + V_CONFIG + i);
        }
    }

    for (size_t i = 0; i < sizeof(g_rx_desc); ++i) ((uint8_t *)g_rx_desc)[i] = 0u;
    for (size_t i = 0; i < sizeof(g_rx_avail); ++i) ((uint8_t *)&g_rx_avail)[i] = 0u;
    for (size_t i = 0; i < sizeof(g_rx_used); ++i) ((uint8_t *)&g_rx_used)[i] = 0u;
    for (size_t i = 0; i < sizeof(g_tx_desc); ++i) ((uint8_t *)g_tx_desc)[i] = 0u;
    for (size_t i = 0; i < sizeof(g_tx_avail); ++i) ((uint8_t *)&g_tx_avail)[i] = 0u;
    for (size_t i = 0; i < sizeof(g_tx_used); ++i) ((uint8_t *)&g_tx_used)[i] = 0u;
    g_rx_last_used = 0u;
    g_tx_last_used = 0u;

    if (setup_queue(0u, g_rx_desc, &g_rx_avail, &g_rx_used) != AK_OK ||
        setup_queue(1u, g_tx_desc, &g_tx_avail, &g_tx_used) != AK_OK) {
        return AK_EFAULT;
    }

    /* Pre-post all 16 RX DMA buffers to receive Ethernet frames */
    for (uint16_t i = 0; i < NET_QSIZE; ++i) {
        g_rx_desc[i].addr  = (uint64_t)(uintptr_t)g_rx_bufs[i];
        g_rx_desc[i].len   = NET_BUF_SIZE;
        g_rx_desc[i].flags = VIRTQ_DESC_F_WRITE;
        g_rx_desc[i].next  = 0u;
        g_rx_avail.ring[i] = i;
    }
    __asm__ volatile("dsb sy" ::: "memory");
    g_rx_avail.idx = NET_QSIZE;
    __asm__ volatile("dsb sy" ::: "memory");

    st |= V_STAT_DRIVER_OK;
    nreg_w(V_STATUS, st);
    __asm__ volatile("dsb sy" ::: "memory");
    nreg_w(V_QUEUE_NOTIFY, 0u);

    g_net_ready = 1;
    uart_puts("[VIRTIO-NET] Ready Ethernet NIC @ ");
    uart_put_hex64(g_net_base);
    uart_puts("\n");
    return AK_OK;
}

int virtio_net_is_ready(void)
{
    return g_net_ready;
}

void virtio_net_get_mac(uint8_t mac_out[6])
{
    for (int i = 0; i < 6; ++i) mac_out[i] = g_mac[i];
}

ak_status_t virtio_net_tx(const uint8_t *eth_frame, size_t len)
{
    if (!g_net_ready || !eth_frame || len == 0u || len > AK_NET_MAX_FRAME) {
        return AK_EINVAL;
    }
    ak_spin_lock(&g_net_lock);
    /* Zero 12-byte virtio_net_hdr_v1 prefix + copy raw Ethernet II frame */
    for (size_t i = 0; i < NET_HDR_LEN; ++i) g_tx_buf[i] = 0u;
    for (size_t i = 0; i < len; ++i) g_tx_buf[NET_HDR_LEN + i] = eth_frame[i];

    g_tx_desc[0].addr  = (uint64_t)(uintptr_t)g_tx_buf;
    g_tx_desc[0].len   = (uint32_t)(NET_HDR_LEN + len);
    g_tx_desc[0].flags = 0u;
    g_tx_desc[0].next  = 0u;

    uint16_t slot = (uint16_t)(g_tx_avail.idx % NET_QSIZE);
    g_tx_avail.ring[slot] = 0u;
    __asm__ volatile("dsb sy" ::: "memory");
    g_tx_avail.idx = (uint16_t)(g_tx_avail.idx + 1u);
    __asm__ volatile("dsb sy" ::: "memory");
    nreg_w(V_QUEUE_NOTIFY, 1u);

    ak_ns_t deadline = arch_time_ns() + 2000000000ULL;
    ak_status_t rc = AK_ETIMEDOUT;
    while (arch_time_ns() < deadline) {
        __asm__ volatile("dsb sy" ::: "memory");
        if (*(volatile uint16_t *)&g_tx_used.idx != g_tx_last_used) {
            g_tx_last_used = *(volatile uint16_t *)&g_tx_used.idx;
            uint32_t isr = nreg_r(V_INT_STATUS);
            if (isr) nreg_w(V_INT_ACK, isr);
            g_net_tx_frames += 1ULL;
            rc = AK_OK;
            break;
        }
        __asm__ volatile("yield");
    }
    ak_spin_unlock(&g_net_lock);
    return rc;
}

int virtio_net_rx_poll(uint8_t *eth_out, size_t cap, size_t *out_len)
{
    if (!g_net_ready || !eth_out || !out_len) return 0;
    ak_spin_lock(&g_net_lock);
    __asm__ volatile("dsb sy" ::: "memory");
    uint16_t used_idx = *(volatile uint16_t *)&g_rx_used.idx;
    if (used_idx == g_rx_last_used) {
        ak_spin_unlock(&g_net_lock);
        return 0;
    }

    uint16_t slot = (uint16_t)(g_rx_last_used % NET_QSIZE);
    uint32_t desc_id = g_rx_used.ring[slot].id;
    uint32_t total_len = g_rx_used.ring[slot].len;
    g_rx_last_used = (uint16_t)(g_rx_last_used + 1u);

    int got = 0;
    if (desc_id < NET_QSIZE && total_len > NET_HDR_LEN) {
        size_t flen = (size_t)(total_len - NET_HDR_LEN);
        if (flen > cap) flen = cap;
        for (size_t i = 0; i < flen; ++i) {
            eth_out[i] = g_rx_bufs[desc_id][NET_HDR_LEN + i];
        }
        *out_len = flen;
        g_net_rx_frames += 1ULL;
        got = 1;
    }

    /* Re-post RX buffer immediately */
    if (desc_id < NET_QSIZE) {
        uint16_t aslot = (uint16_t)(g_rx_avail.idx % NET_QSIZE);
        g_rx_avail.ring[aslot] = (uint16_t)desc_id;
        __asm__ volatile("dsb sy" ::: "memory");
        g_rx_avail.idx = (uint16_t)(g_rx_avail.idx + 1u);
        __asm__ volatile("dsb sy" ::: "memory");
        nreg_w(V_QUEUE_NOTIFY, 0u);
    }
    uint32_t isr = nreg_r(V_INT_STATUS);
    if (isr) nreg_w(V_INT_ACK, isr);
    ak_spin_unlock(&g_net_lock);
    return got;
}
