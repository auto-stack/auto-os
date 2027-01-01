/* AutoKernel MMU ARM64: VirtIO-MMIO v2 Modern 2D GPU Driver (QEMU virt). */
#ifndef AUTOKERNEL_MMU_VIRTIO_GPU_H
#define AUTOKERNEL_MMU_VIRTIO_GPU_H

#include <stdint.h>
#include "autokernel/ak_types.h"

#define AK_GPU_WIDTH  320u
#define AK_GPU_HEIGHT 240u

ak_status_t virtio_gpu_init(void);
int         virtio_gpu_is_ready(void);
ak_status_t virtio_gpu_present_scene(uint32_t bg_rgb, uint32_t card_rgb);

extern volatile uint64_t g_gpu_flushes;

#endif /* AUTOKERNEL_MMU_VIRTIO_GPU_H */
