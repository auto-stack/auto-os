/* AutoKernel MMU ARM64: VirtIO-MMIO v2 Modern Block Driver (zero-heap, synchronous DMA). */
#include "virtio_blk.h"
#include "gicv3.h"
#include "uart.h"
#include "smp.h"

static ak_spinlock_t g_blk_lock = { 0u };

#define VIRTIO_MMIO_BASE   0x0A000000ULL
#define VIRTIO_MMIO_STRIDE 0x200ULL
#define VIRTIO_MMIO_SLOTS  32u
#define VIRTIO_MAGIC       0x74726976u /* "virt" */
#define VIRTIO_DEV_BLK     2u

/* VirtIO-MMIO v2 register offsets */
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
#define V_CONFIG        0x100u

#define V_STAT_ACK       1u
#define V_STAT_DRIVER    2u
#define V_STAT_DRIVER_OK 4u
#define V_STAT_FEAT_OK   8u

#define VIRTQ_DESC_F_NEXT  1u
#define VIRTQ_DESC_F_WRITE 2u

#define VIRTIO_BLK_T_IN    0u
#define VIRTIO_BLK_T_OUT   1u
#define VIRTIO_BLK_T_FLUSH 4u

#define QSIZE 16u

typedef struct {
    uint64_t addr;
    uint32_t len;
    uint16_t flags;
    uint16_t next;
} __attribute__((packed)) virtq_desc_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    uint16_t ring[QSIZE];
    uint16_t used_event;
} __attribute__((packed)) virtq_avail_t;

typedef struct {
    uint32_t id;
    uint32_t len;
} __attribute__((packed)) virtq_used_elem_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    virtq_used_elem_t ring[QSIZE];
    uint16_t avail_event;
} __attribute__((packed)) virtq_used_t;

typedef struct {
    uint32_t type;
    uint32_t reserved;
    uint64_t sector;
} __attribute__((packed)) virtio_blk_hdr_t;

static uint64_t g_base = 0ULL;
static uint64_t g_capacity_sectors = 0ULL;
static uint16_t g_last_used_idx = 0u;
volatile uint64_t g_blk_reads = 0ULL;
volatile uint64_t g_blk_writes = 0ULL;

static virtq_desc_t     g_desc[QSIZE] __attribute__((aligned(4096)));
static virtq_avail_t    g_avail       __attribute__((aligned(4096)));
static virtq_used_t     g_used        __attribute__((aligned(4096)));
static virtio_blk_hdr_t g_req_hdr     __attribute__((aligned(64)));
static uint8_t          g_req_status  __attribute__((aligned(64)));
static uint8_t          g_dma_buf[AK_BLK_SECTOR_SIZE] __attribute__((aligned(4096)));

static inline uint32_t vreg_r(uint32_t off)
{
    return *(volatile uint32_t *)(uintptr_t)(g_base + off);
}

static inline void vreg_w(uint32_t off, uint32_t val)
{
    *(volatile uint32_t *)(uintptr_t)(g_base + off) = val;
}

ak_status_t virtio_blk_init(void)
{
    g_base = 0ULL;
    for (uint32_t i = 0; i < VIRTIO_MMIO_SLOTS; ++i) {
        uint64_t cand = VIRTIO_MMIO_BASE + (uint64_t)i * VIRTIO_MMIO_STRIDE;
        uint32_t magic = *(volatile uint32_t *)(uintptr_t)(cand + V_MAGIC);
        uint32_t ver   = *(volatile uint32_t *)(uintptr_t)(cand + V_VERSION);
        uint32_t dev   = *(volatile uint32_t *)(uintptr_t)(cand + V_DEVICE_ID);
        if (magic == VIRTIO_MAGIC && ver == 2u && dev == VIRTIO_DEV_BLK) {
            g_base = cand;
            break;
        }
    }
    if (!g_base) {
        return AK_EINVAL;
    }

    /* Reset device */
    vreg_w(V_STATUS, 0u);
    __asm__ volatile("dsb sy" ::: "memory");

    /* Acknowledge + Driver */
    uint32_t st = V_STAT_ACK | V_STAT_DRIVER;
    vreg_w(V_STATUS, st);

    /* Negotiate VIRTIO_F_VERSION_1 (bit 32) + VIRTIO_BLK_F_FLUSH (bit 9 if offered) */
    vreg_w(V_DEV_FEAT_SEL, 0u);
    uint32_t feat0 = vreg_r(V_DEV_FEAT);
    vreg_w(V_DEV_FEAT_SEL, 1u);
    uint32_t feat1 = vreg_r(V_DEV_FEAT);

    vreg_w(V_DRV_FEAT_SEL, 0u);
    vreg_w(V_DRV_FEAT, feat0 & (1u << 9)); /* FLUSH if supported */
    vreg_w(V_DRV_FEAT_SEL, 1u);
    vreg_w(V_DRV_FEAT, feat1 & 1u);        /* VIRTIO_F_VERSION_1 */

    st |= V_STAT_FEAT_OK;
    vreg_w(V_STATUS, st);
    if ((vreg_r(V_STATUS) & V_STAT_FEAT_OK) == 0u) {
        return AK_EFAULT;
    }

    /* Configure Virtqueue 0 */
    vreg_w(V_QUEUE_SEL, 0u);
    if (vreg_r(V_QUEUE_NUM_MAX) < QSIZE) {
        return AK_ENOMEM;
    }
    vreg_w(V_QUEUE_NUM, QSIZE);

    uint64_t desc_pa  = (uint64_t)(uintptr_t)g_desc;
    uint64_t avail_pa = (uint64_t)(uintptr_t)&g_avail;
    uint64_t used_pa  = (uint64_t)(uintptr_t)&g_used;
    vreg_w(V_QUEUE_DESC_LO, (uint32_t)desc_pa);
    vreg_w(V_QUEUE_DESC_HI, (uint32_t)(desc_pa >> 32));
    vreg_w(V_QUEUE_DRV_LO,  (uint32_t)avail_pa);
    vreg_w(V_QUEUE_DRV_HI,  (uint32_t)(avail_pa >> 32));
    vreg_w(V_QUEUE_DEV_LO,  (uint32_t)used_pa);
    vreg_w(V_QUEUE_DEV_HI,  (uint32_t)(used_pa >> 32));

    g_avail.flags = 0u;
    g_avail.idx = 0u;
    g_used.flags = 0u;
    g_used.idx = 0u;
    g_last_used_idx = 0u;

    vreg_w(V_QUEUE_READY, 1u);
    st |= V_STAT_DRIVER_OK;
    vreg_w(V_STATUS, st);
    __asm__ volatile("dsb sy" ::: "memory");

    uint64_t cap_lo = vreg_r(V_CONFIG + 0u);
    uint64_t cap_hi = vreg_r(V_CONFIG + 4u);
    g_capacity_sectors = cap_lo | (cap_hi << 32);

    uart_puts("[VIRTIO-BLK] Found VirtIO-MMIO v2 block device @ ");
    uart_put_hex64(g_base);
    uart_puts(" sectors=");
    uart_put_u64(g_capacity_sectors);
    uart_puts("\n");
    return AK_OK;
}

static ak_status_t virtio_blk_do_io_buf(uint32_t type, uint64_t sector, void *buf, uint32_t bytes, int device_writes_buf)
{
    if (!g_base) {
        return AK_EINVAL;
    }
    g_req_hdr.type = type;
    g_req_hdr.reserved = 0u;
    g_req_hdr.sector = sector;
    g_req_status = 0xffu;

    g_desc[0].addr  = (uint64_t)(uintptr_t)&g_req_hdr;
    g_desc[0].len   = sizeof(g_req_hdr);
    g_desc[0].flags = VIRTQ_DESC_F_NEXT;
    g_desc[0].next  = 1u;

    if (buf != NULL && bytes > 0u) {
        g_desc[1].addr  = (uint64_t)(uintptr_t)buf;
        g_desc[1].len   = bytes;
        g_desc[1].flags = (uint16_t)(VIRTQ_DESC_F_NEXT | (device_writes_buf ? VIRTQ_DESC_F_WRITE : 0u));
        g_desc[1].next  = 2u;

        g_desc[2].addr  = (uint64_t)(uintptr_t)&g_req_status;
        g_desc[2].len   = 1u;
        g_desc[2].flags = VIRTQ_DESC_F_WRITE;
        g_desc[2].next  = 0u;
    } else {
        g_desc[1].addr  = (uint64_t)(uintptr_t)&g_req_status;
        g_desc[1].len   = 1u;
        g_desc[1].flags = VIRTQ_DESC_F_WRITE;
        g_desc[1].next  = 0u;
    }

    uint16_t slot = (uint16_t)(g_avail.idx % QSIZE);
    g_avail.ring[slot] = 0u;
    __asm__ volatile("dsb sy" ::: "memory");
    g_avail.idx = (uint16_t)(g_avail.idx + 1u);
    __asm__ volatile("dsb sy" ::: "memory");
    vreg_w(V_QUEUE_NOTIFY, 0u);

    ak_ns_t deadline = arch_time_ns() + 2000000000ULL;
    while (arch_time_ns() < deadline) {
        __asm__ volatile("dsb sy" ::: "memory");
        if (*(volatile uint16_t *)&g_used.idx != g_last_used_idx) {
            g_last_used_idx = *(volatile uint16_t *)&g_used.idx;
            uint32_t isr = vreg_r(V_INT_STATUS);
            if (isr) {
                vreg_w(V_INT_ACK, isr);
            }
            return (g_req_status == 0u) ? AK_OK : AK_EFAULT;
        }
        __asm__ volatile("yield");
    }
    return AK_ETIMEDOUT;
}

static ak_status_t virtio_blk_do_io(uint32_t type, uint64_t sector, int has_data, int device_writes_buf)
{
    return virtio_blk_do_io_buf(type, sector, has_data ? g_dma_buf : NULL,
                                has_data ? AK_BLK_SECTOR_SIZE : 0u, device_writes_buf);
}

ak_status_t virtio_blk_read_sectors(uint64_t start_sector, void *buf, uint32_t count)
{
    if (!buf || count == 0u || start_sector + count > g_capacity_sectors) {
        return AK_EINVAL;
    }
    ak_spin_lock(&g_blk_lock);
    uint8_t *dst = (uint8_t *)buf;
    uint32_t done = 0u;
    ak_status_t rc = AK_OK;
    while (done < count) {
        uint32_t chunk = (count - done > 64u) ? 64u : (count - done);
        rc = virtio_blk_do_io_buf(VIRTIO_BLK_T_IN, start_sector + done,
                                  dst + (uint64_t)done * AK_BLK_SECTOR_SIZE,
                                  chunk * AK_BLK_SECTOR_SIZE, 1);
        if (rc != AK_OK) break;
        g_blk_reads += chunk;
        done += chunk;
    }
    ak_spin_unlock(&g_blk_lock);
    return rc;
}

ak_status_t virtio_blk_read_sector(uint64_t sector, void *buf512)
{
    if (!buf512 || sector >= g_capacity_sectors) {
        return AK_EINVAL;
    }
    ak_spin_lock(&g_blk_lock);
    ak_status_t rc = virtio_blk_do_io(VIRTIO_BLK_T_IN, sector, 1, 1);
    if (rc == AK_OK) {
        uint8_t *dst = (uint8_t *)buf512;
        for (size_t i = 0; i < AK_BLK_SECTOR_SIZE; ++i) {
            dst[i] = g_dma_buf[i];
        }
        g_blk_reads += 1ULL;
    }
    ak_spin_unlock(&g_blk_lock);
    return rc;
}

ak_status_t virtio_blk_write_sector(uint64_t sector, const void *buf512)
{
    if (!buf512 || sector >= g_capacity_sectors) {
        return AK_EINVAL;
    }
    ak_spin_lock(&g_blk_lock);
    const uint8_t *src = (const uint8_t *)buf512;
    for (size_t i = 0; i < AK_BLK_SECTOR_SIZE; ++i) {
        g_dma_buf[i] = src[i];
    }
    ak_status_t rc = virtio_blk_do_io(VIRTIO_BLK_T_OUT, sector, 1, 0);
    if (rc == AK_OK) {
        g_blk_writes += 1ULL;
    }
    ak_spin_unlock(&g_blk_lock);
    return rc;
}

ak_status_t virtio_blk_flush(void)
{
    ak_spin_lock(&g_blk_lock);
    ak_status_t rc = virtio_blk_do_io(VIRTIO_BLK_T_FLUSH, 0ULL, 0, 0);
    ak_spin_unlock(&g_blk_lock);
    return rc;
}

uint64_t virtio_blk_capacity_sectors(void)
{
    return g_capacity_sectors;
}
