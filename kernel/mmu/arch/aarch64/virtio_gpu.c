/* AutoKernel MMU ARM64: VirtIO-MMIO v2 Modern 2D GPU Driver (zero-heap, synchronous controlq). */
#include "virtio_gpu.h"
#include "gicv3.h"
#include "uart.h"

#define VIRTIO_MMIO_BASE   0x0A000000ULL
#define VIRTIO_MMIO_STRIDE 0x200ULL
#define VIRTIO_MMIO_SLOTS  32u
#define VIRTIO_MAGIC       0x74726976u
#define VIRTIO_DEV_GPU     16u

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

#define VIRTQ_DESC_F_NEXT  1u
#define VIRTQ_DESC_F_WRITE 2u
#define GPU_QSIZE          16u

/* VirtIO GPU 2D command & response types */
#define VIRTIO_GPU_CMD_GET_DISPLAY_INFO        0x0100u
#define VIRTIO_GPU_CMD_RESOURCE_CREATE_2D      0x0101u
#define VIRTIO_GPU_CMD_SET_SCANOUT             0x0103u
#define VIRTIO_GPU_CMD_RESOURCE_FLUSH          0x0104u
#define VIRTIO_GPU_CMD_TRANSFER_TO_HOST_2D     0x0105u
#define VIRTIO_GPU_CMD_RESOURCE_ATTACH_BACKING 0x0106u

#define VIRTIO_GPU_RESP_OK_NODATA       0x1100u
#define VIRTIO_GPU_RESP_OK_DISPLAY_INFO 0x1101u
#define VIRTIO_GPU_FORMAT_B8G8R8X8      2u

typedef struct {
    uint64_t addr;
    uint32_t len;
    uint16_t flags;
    uint16_t next;
} __attribute__((packed)) vq_desc_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    uint16_t ring[GPU_QSIZE];
    uint16_t used_event;
} __attribute__((packed)) vq_avail_t;

typedef struct {
    uint32_t id;
    uint32_t len;
} __attribute__((packed)) vq_used_elem_t;

typedef struct {
    uint16_t flags;
    uint16_t idx;
    vq_used_elem_t ring[GPU_QSIZE];
    uint16_t avail_event;
} __attribute__((packed)) vq_used_t;

typedef struct {
    uint32_t type;
    uint32_t flags;
    uint64_t fence_id;
    uint32_t ctx_id;
    uint32_t padding;
} __attribute__((packed)) gpu_ctrl_hdr_t;

typedef struct {
    uint32_t x, y, width, height;
} __attribute__((packed)) gpu_rect_t;

typedef struct {
    gpu_ctrl_hdr_t hdr;
    uint32_t resource_id;
    uint32_t format;
    uint32_t width;
    uint32_t height;
} __attribute__((packed)) gpu_res_create_2d_t;

typedef struct {
    gpu_ctrl_hdr_t hdr;
    uint32_t resource_id;
    uint32_t nr_entries;
    uint64_t addr;
    uint32_t length;
    uint32_t padding;
} __attribute__((packed)) gpu_attach_backing_1_t;

typedef struct {
    gpu_ctrl_hdr_t hdr;
    gpu_rect_t r;
    uint32_t scanout_id;
    uint32_t resource_id;
} __attribute__((packed)) gpu_set_scanout_t;

typedef struct {
    gpu_ctrl_hdr_t hdr;
    gpu_rect_t r;
    uint64_t offset;
    uint32_t resource_id;
    uint32_t padding;
} __attribute__((packed)) gpu_transfer_2d_t;

typedef struct {
    gpu_ctrl_hdr_t hdr;
    gpu_rect_t r;
    uint32_t resource_id;
    uint32_t padding;
} __attribute__((packed)) gpu_flush_t;

static uint64_t g_gpu_base = 0ULL;
static int g_gpu_ready = 0;
static uint16_t g_gpu_last_used = 0u;
volatile uint64_t g_gpu_flushes = 0ULL;

static vq_desc_t  g_gpu_desc[GPU_QSIZE] __attribute__((aligned(4096)));
static vq_avail_t g_gpu_avail           __attribute__((aligned(4096)));
static vq_used_t  g_gpu_used            __attribute__((aligned(4096)));
static uint8_t    g_gpu_req_buf[256]    __attribute__((aligned(64)));
static uint8_t    g_gpu_resp_buf[512]   __attribute__((aligned(64)));

/* 320 x 240 x 4 B = 307,200 bytes static 4 KiB-aligned scanout framebuffer */
static uint32_t   g_fb[AK_GPU_WIDTH * AK_GPU_HEIGHT] __attribute__((aligned(4096)));

static inline uint32_t greg_r(uint32_t off)
{
    return *(volatile uint32_t *)(uintptr_t)(g_gpu_base + off);
}

static inline void greg_w(uint32_t off, uint32_t val)
{
    *(volatile uint32_t *)(uintptr_t)(g_gpu_base + off) = val;
}

static ak_status_t gpu_send_cmd(const void *req, uint32_t req_len, uint32_t resp_len, uint32_t *out_resp_type)
{
    if (!g_gpu_base || req_len > sizeof(g_gpu_req_buf) || resp_len > sizeof(g_gpu_resp_buf)) {
        return AK_EINVAL;
    }
    const uint8_t *s = (const uint8_t *)req;
    for (uint32_t i = 0; i < req_len; ++i) g_gpu_req_buf[i] = s[i];
    for (uint32_t i = 0; i < resp_len; ++i) g_gpu_resp_buf[i] = 0u;

    g_gpu_desc[0].addr  = (uint64_t)(uintptr_t)g_gpu_req_buf;
    g_gpu_desc[0].len   = req_len;
    g_gpu_desc[0].flags = VIRTQ_DESC_F_NEXT;
    g_gpu_desc[0].next  = 1u;

    g_gpu_desc[1].addr  = (uint64_t)(uintptr_t)g_gpu_resp_buf;
    g_gpu_desc[1].len   = resp_len;
    g_gpu_desc[1].flags = VIRTQ_DESC_F_WRITE;
    g_gpu_desc[1].next  = 0u;

    uint16_t slot = (uint16_t)(g_gpu_avail.idx % GPU_QSIZE);
    g_gpu_avail.ring[slot] = 0u;
    __asm__ volatile("dsb sy" ::: "memory");
    g_gpu_avail.idx = (uint16_t)(g_gpu_avail.idx + 1u);
    __asm__ volatile("dsb sy" ::: "memory");
    greg_w(V_QUEUE_NOTIFY, 0u);

    ak_ns_t deadline = arch_time_ns() + 2000000000ULL;
    while (arch_time_ns() < deadline) {
        __asm__ volatile("dsb sy" ::: "memory");
        if (*(volatile uint16_t *)&g_gpu_used.idx != g_gpu_last_used) {
            g_gpu_last_used = *(volatile uint16_t *)&g_gpu_used.idx;
            uint32_t isr = greg_r(V_INT_STATUS);
            if (isr) greg_w(V_INT_ACK, isr);
            const gpu_ctrl_hdr_t *rh = (const gpu_ctrl_hdr_t *)(const void *)g_gpu_resp_buf;
            if (out_resp_type) *out_resp_type = rh->type;
            return (rh->type >= VIRTIO_GPU_RESP_OK_NODATA && rh->type <= 0x11ffu) ? AK_OK : AK_EFAULT;
        }
        __asm__ volatile("yield");
    }
    return AK_ETIMEDOUT;
}

ak_status_t virtio_gpu_init(void)
{
    g_gpu_base = 0ULL;
    g_gpu_ready = 0;
    for (uint32_t i = 0; i < VIRTIO_MMIO_SLOTS; ++i) {
        uint64_t cand = VIRTIO_MMIO_BASE + (uint64_t)i * VIRTIO_MMIO_STRIDE;
        uint32_t magic = *(volatile uint32_t *)(uintptr_t)(cand + V_MAGIC);
        uint32_t ver   = *(volatile uint32_t *)(uintptr_t)(cand + V_VERSION);
        uint32_t dev   = *(volatile uint32_t *)(uintptr_t)(cand + V_DEVICE_ID);
        if (magic == VIRTIO_MAGIC && ver == 2u && dev == VIRTIO_DEV_GPU) {
            g_gpu_base = cand;
            break;
        }
    }
    if (!g_gpu_base) {
        return AK_EINVAL;
    }

    greg_w(V_STATUS, 0u);
    __asm__ volatile("dsb sy" ::: "memory");
    uint32_t st = V_STAT_ACK | V_STAT_DRIVER;
    greg_w(V_STATUS, st);

    greg_w(V_DEV_FEAT_SEL, 1u);
    uint32_t feat1 = greg_r(V_DEV_FEAT);
    greg_w(V_DRV_FEAT_SEL, 0u);
    greg_w(V_DRV_FEAT, 0u);
    greg_w(V_DRV_FEAT_SEL, 1u);
    greg_w(V_DRV_FEAT, feat1 & 1u); /* VIRTIO_F_VERSION_1 */

    st |= V_STAT_FEAT_OK;
    greg_w(V_STATUS, st);
    if ((greg_r(V_STATUS) & V_STAT_FEAT_OK) == 0u) {
        return AK_EFAULT;
    }

    greg_w(V_QUEUE_SEL, 0u);
    if (greg_r(V_QUEUE_NUM_MAX) < GPU_QSIZE) {
        return AK_ENOMEM;
    }
    greg_w(V_QUEUE_NUM, GPU_QSIZE);
    uint64_t dpa = (uint64_t)(uintptr_t)g_gpu_desc;
    uint64_t apa = (uint64_t)(uintptr_t)&g_gpu_avail;
    uint64_t upa = (uint64_t)(uintptr_t)&g_gpu_used;
    greg_w(V_QUEUE_DESC_LO, (uint32_t)dpa);
    greg_w(V_QUEUE_DESC_HI, (uint32_t)(dpa >> 32));
    greg_w(V_QUEUE_DRV_LO,  (uint32_t)apa);
    greg_w(V_QUEUE_DRV_HI,  (uint32_t)(apa >> 32));
    greg_w(V_QUEUE_DEV_LO,  (uint32_t)upa);
    greg_w(V_QUEUE_DEV_HI,  (uint32_t)(upa >> 32));
    g_gpu_avail.flags = 0u;
    g_gpu_avail.idx = 0u;
    g_gpu_used.flags = 0u;
    g_gpu_used.idx = 0u;
    g_gpu_last_used = 0u;

    greg_w(V_QUEUE_READY, 1u);
    st |= V_STAT_DRIVER_OK;
    greg_w(V_STATUS, st);
    __asm__ volatile("dsb sy" ::: "memory");

    /* 1. CREATE_2D resource 1 (320x240 B8G8R8X8) */
    gpu_res_create_2d_t c2d = {
        .hdr = { .type = VIRTIO_GPU_CMD_RESOURCE_CREATE_2D },
        .resource_id = 1u,
        .format = VIRTIO_GPU_FORMAT_B8G8R8X8,
        .width = AK_GPU_WIDTH,
        .height = AK_GPU_HEIGHT,
    };
    if (gpu_send_cmd(&c2d, sizeof(c2d), sizeof(gpu_ctrl_hdr_t), NULL) != AK_OK) {
        return AK_EFAULT;
    }

    /* 2. ATTACH_BACKING to static 4 KiB-aligned g_fb */
    gpu_attach_backing_1_t att = {
        .hdr = { .type = VIRTIO_GPU_CMD_RESOURCE_ATTACH_BACKING },
        .resource_id = 1u,
        .nr_entries = 1u,
        .addr = (uint64_t)(uintptr_t)g_fb,
        .length = sizeof(g_fb),
        .padding = 0u,
    };
    if (gpu_send_cmd(&att, sizeof(att), sizeof(gpu_ctrl_hdr_t), NULL) != AK_OK) {
        return AK_EFAULT;
    }

    /* 3. SET_SCANOUT 0 -> resource 1 */
    gpu_set_scanout_t ss = {
        .hdr = { .type = VIRTIO_GPU_CMD_SET_SCANOUT },
        .r = { 0u, 0u, AK_GPU_WIDTH, AK_GPU_HEIGHT },
        .scanout_id = 0u,
        .resource_id = 1u,
    };
    if (gpu_send_cmd(&ss, sizeof(ss), sizeof(gpu_ctrl_hdr_t), NULL) != AK_OK) {
        return AK_EFAULT;
    }

    g_gpu_ready = 1;
    uart_puts("[VIRTIO-GPU] Ready 2D scanout @ ");
    uart_put_hex64(g_gpu_base);
    uart_puts(" 320x240 B8G8R8X8\n");
    return AK_OK;
}

int virtio_gpu_is_ready(void)
{
    return g_gpu_ready;
}

/* Convert 0x00RRGGBB into little-endian B8G8R8X8 memory pixel word (byte0=B, byte1=G, byte2=R, byte3=0xFF) */
static uint32_t rgb_to_bgrx(uint32_t rgb)
{
    uint32_t r = (rgb >> 16) & 0xffu;
    uint32_t g = (rgb >> 8)  & 0xffu;
    uint32_t b = (rgb >> 0)  & 0xffu;
    return 0xff000000u | (r << 16) | (g << 8) | b;
}

static void gpu_fill_rect(uint32_t x0, uint32_t y0, uint32_t w, uint32_t h, uint32_t rgb)
{
    uint32_t px = rgb_to_bgrx(rgb);
    for (uint32_t y = y0; y < y0 + h && y < AK_GPU_HEIGHT; ++y) {
        for (uint32_t x = x0; x < x0 + w && x < AK_GPU_WIDTH; ++x) {
            g_fb[y * AK_GPU_WIDTH + x] = px;
        }
    }
}

ak_status_t virtio_gpu_present_scene(uint32_t bg_rgb, uint32_t card_rgb)
{
    if (!g_gpu_ready) {
        return AK_EINVAL;
    }
    /* AutoUI M1 Multi-Widget Desktop Scene (320x240 B8G8R8X8):
     *  - Desktop canvas: bg_rgb (#102030)
     *  - Top Status Bar (y=0..25): #0F172A + AutoOS badge (#0EA5E9) + SMP/Net indicator (#22C55E)
     *  - Telemetry Cards (y=36..79): #1E293B with status pills
     *  - Center Interactive AutoUI Card (x=60..259, y=96..215): card_rgb (#2060E0 -> #20E060) */
    gpu_fill_rect(0u, 0u, AK_GPU_WIDTH, AK_GPU_HEIGHT, bg_rgb);
    gpu_fill_rect(0u, 0u, AK_GPU_WIDTH, 26u, 0x0F172Au);
    gpu_fill_rect(10u, 7u, 28u, 12u, 0x0EA5E9u);
    gpu_fill_rect(278u, 8u, 32u, 10u, 0x22C55Eu);
    gpu_fill_rect(20u, 36u, 132u, 44u, 0x1E293Bu);
    gpu_fill_rect(30u, 46u, 16u, 10u, 0x22C55Eu);
    gpu_fill_rect(168u, 36u, 132u, 44u, 0x1E293Bu);
    gpu_fill_rect(178u, 46u, 16u, 10u, 0xF59E0Bu);
    gpu_fill_rect(60u, 96u, 200u, 120u, card_rgb);
    __asm__ volatile("dsb sy" ::: "memory");

    gpu_transfer_2d_t tx = {
        .hdr = { .type = VIRTIO_GPU_CMD_TRANSFER_TO_HOST_2D },
        .r = { 0u, 0u, AK_GPU_WIDTH, AK_GPU_HEIGHT },
        .offset = 0ULL,
        .resource_id = 1u,
        .padding = 0u,
    };
    if (gpu_send_cmd(&tx, sizeof(tx), sizeof(gpu_ctrl_hdr_t), NULL) != AK_OK) {
        return AK_EFAULT;
    }

    gpu_flush_t fl = {
        .hdr = { .type = VIRTIO_GPU_CMD_RESOURCE_FLUSH },
        .r = { 0u, 0u, AK_GPU_WIDTH, AK_GPU_HEIGHT },
        .resource_id = 1u,
        .padding = 0u,
    };
    if (gpu_send_cmd(&fl, sizeof(fl), sizeof(gpu_ctrl_hdr_t), NULL) != AK_OK) {
        return AK_EFAULT;
    }
    g_gpu_flushes += 1ULL;
    return AK_OK;
}
