/* AutoKernel MMU ARM64: VirtIO-MMIO v2 Modern Input Driver (zero-heap eventq). */
#include "virtio_input.h"
#include "uart.h"

#define VIRTIO_MMIO_BASE   0x0A000000ULL
#define VIRTIO_MMIO_STRIDE 0x200ULL
#define VIRTIO_MMIO_SLOTS  32u
#define VIRTIO_MAGIC       0x74726976u
#define VIRTIO_DEV_INPUT   18u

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
#define V_QUEUE_DESC_LO 0x080u
#define V_QUEUE_DESC_HI 0x084u
#define V_QUEUE_DRV_LO  0x090u
#define V_QUEUE_DRV_HI  0x094u
#define V_QUEUE_DEV_LO  0x0A0u
#define V_QUEUE_DEV_HI  0x0A4u

#define V_STAT_ACK       1u
#define V_STAT_DRIVER    2u
#define V_STAT_DRIVER_OK 4u
#define V_STAT_FEAT_OK   8u

#define VIRTQ_DESC_F_WRITE 2u
#define INP_QSIZE          16u

typedef struct {
    uint64_t addr;
    uint32_t len;
    uint16_t flags;
    uint16_t next;
} __attribute__((packed)) ivq_desc_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    uint16_t ring[INP_QSIZE];
    uint16_t used_event;
} __attribute__((packed)) ivq_avail_t;

typedef struct {
    uint32_t id;
    uint32_t len;
} __attribute__((packed)) ivq_used_elem_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    ivq_used_elem_t ring[INP_QSIZE];
    uint16_t avail_event;
} __attribute__((packed)) ivq_used_t;

static uint64_t g_inp_base = 0ULL;
static int g_inp_ready = 0;
static uint16_t g_inp_last_used = 0u;
volatile uint64_t g_input_events_rx = 0ULL;

static ivq_desc_t       g_inp_desc[INP_QSIZE]  __attribute__((aligned(4096)));
static ivq_avail_t      g_inp_avail            __attribute__((aligned(4096)));
static ivq_used_t       g_inp_used             __attribute__((aligned(4096)));
static ak_input_event_t g_inp_bufs[INP_QSIZE]  __attribute__((aligned(64)));

static inline uint32_t ireg_r(uint32_t off)
{
    return *(volatile uint32_t *)(uintptr_t)(g_inp_base + off);
}

static inline void ireg_w(uint32_t off, uint32_t val)
{
    *(volatile uint32_t *)(uintptr_t)(g_inp_base + off) = val;
}

ak_status_t virtio_input_init(void)
{
    g_inp_base = 0ULL;
    g_inp_ready = 0;
    for (uint32_t i = 0; i < VIRTIO_MMIO_SLOTS; ++i) {
        uint64_t cand = VIRTIO_MMIO_BASE + (uint64_t)i * VIRTIO_MMIO_STRIDE;
        uint32_t magic = *(volatile uint32_t *)(uintptr_t)(cand + V_MAGIC);
        uint32_t ver   = *(volatile uint32_t *)(uintptr_t)(cand + V_VERSION);
        uint32_t dev   = *(volatile uint32_t *)(uintptr_t)(cand + V_DEVICE_ID);
        if (magic == VIRTIO_MAGIC && ver == 2u && dev == VIRTIO_DEV_INPUT) {
            g_inp_base = cand;
            break;
        }
    }
    if (!g_inp_base) {
        return AK_EINVAL;
    }

    ireg_w(V_STATUS, 0u);
    __asm__ volatile("dsb sy" ::: "memory");
    uint32_t st = V_STAT_ACK | V_STAT_DRIVER;
    ireg_w(V_STATUS, st);

    ireg_w(V_DEV_FEAT_SEL, 1u);
    uint32_t feat1 = ireg_r(V_DEV_FEAT);
    ireg_w(V_DRV_FEAT_SEL, 0u);
    ireg_w(V_DRV_FEAT, 0u);
    ireg_w(V_DRV_FEAT_SEL, 1u);
    ireg_w(V_DRV_FEAT, feat1 & 1u);

    st |= V_STAT_FEAT_OK;
    ireg_w(V_STATUS, st);
    if ((ireg_r(V_STATUS) & V_STAT_FEAT_OK) == 0u) {
        return AK_EFAULT;
    }

    ireg_w(V_QUEUE_SEL, 0u);
    if (ireg_r(V_QUEUE_NUM_MAX) < INP_QSIZE) {
        return AK_ENOMEM;
    }
    ireg_w(V_QUEUE_NUM, INP_QSIZE);
    uint64_t dpa = (uint64_t)(uintptr_t)g_inp_desc;
    uint64_t apa = (uint64_t)(uintptr_t)&g_inp_avail;
    uint64_t upa = (uint64_t)(uintptr_t)&g_inp_used;
    ireg_w(V_QUEUE_DESC_LO, (uint32_t)dpa);
    ireg_w(V_QUEUE_DESC_HI, (uint32_t)(dpa >> 32));
    ireg_w(V_QUEUE_DRV_LO,  (uint32_t)apa);
    ireg_w(V_QUEUE_DRV_HI,  (uint32_t)(apa >> 32));
    ireg_w(V_QUEUE_DEV_LO,  (uint32_t)upa);
    ireg_w(V_QUEUE_DEV_HI,  (uint32_t)(upa >> 32));

    g_inp_avail.flags = 0u;
    g_inp_used.flags = 0u;
    g_inp_used.idx = 0u;
    g_inp_last_used = 0u;
    for (uint16_t i = 0; i < INP_QSIZE; ++i) {
        g_inp_desc[i].addr  = (uint64_t)(uintptr_t)&g_inp_bufs[i];
        g_inp_desc[i].len   = sizeof(ak_input_event_t);
        g_inp_desc[i].flags = VIRTQ_DESC_F_WRITE;
        g_inp_desc[i].next  = 0u;
        g_inp_avail.ring[i] = i;
    }
    __asm__ volatile("dsb sy" ::: "memory");
    g_inp_avail.idx = INP_QSIZE;
    __asm__ volatile("dsb sy" ::: "memory");

    ireg_w(V_QUEUE_READY, 1u);
    st |= V_STAT_DRIVER_OK;
    ireg_w(V_STATUS, st);
    __asm__ volatile("dsb sy" ::: "memory");
    ireg_w(V_QUEUE_NOTIFY, 0u);

    g_inp_ready = 1;
    uart_puts("[VIRTIO-INPUT] Ready keyboard eventq @ ");
    uart_put_hex64(g_inp_base);
    uart_puts("\n");
    return AK_OK;
}

int virtio_input_is_ready(void)
{
    return g_inp_ready;
}

int virtio_input_poll(ak_input_event_t *out)
{
    if (!g_inp_ready || !out) {
        return 0;
    }
    __asm__ volatile("dsb sy" ::: "memory");
    uint16_t cur_used = *(volatile uint16_t *)&g_inp_used.idx;
    if (cur_used == g_inp_last_used) {
        return 0;
    }
    uint16_t slot = (uint16_t)(g_inp_last_used % INP_QSIZE);
    uint32_t desc_id = g_inp_used.ring[slot].id % INP_QSIZE;
    *out = g_inp_bufs[desc_id];
    g_inp_last_used = (uint16_t)(g_inp_last_used + 1u);
    g_input_events_rx += 1ULL;

    /* Re-post descriptor back to avail ring */
    uint16_t aslot = (uint16_t)(g_inp_avail.idx % INP_QSIZE);
    g_inp_avail.ring[aslot] = (uint16_t)desc_id;
    __asm__ volatile("dsb sy" ::: "memory");
    g_inp_avail.idx = (uint16_t)(g_inp_avail.idx + 1u);
    __asm__ volatile("dsb sy" ::: "memory");
    ireg_w(V_QUEUE_NOTIFY, 0u);

    uint32_t isr = ireg_r(V_INT_STATUS);
    if (isr) ireg_w(V_INT_ACK, isr);
    return 1;
}
