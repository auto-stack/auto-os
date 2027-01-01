/* AutoKernel MMU ARM64: VirtIO-MMIO v2 Modern Block Device Driver (QEMU virt). */
#ifndef AUTOKERNEL_MMU_VIRTIO_BLK_H
#define AUTOKERNEL_MMU_VIRTIO_BLK_H

#include <stdint.h>
#include "autokernel/ak_types.h"

#define AK_BLK_SECTOR_SIZE 512u

ak_status_t virtio_blk_init(void);
ak_status_t virtio_blk_read_sector(uint64_t sector, void *buf512);
ak_status_t virtio_blk_read_sectors(uint64_t start_sector, void *buf, uint32_t count);
ak_status_t virtio_blk_write_sector(uint64_t sector, const void *buf512);
ak_status_t virtio_blk_flush(void);
uint64_t    virtio_blk_capacity_sectors(void);

extern volatile uint64_t g_blk_reads;
extern volatile uint64_t g_blk_writes;

#endif /* AUTOKERNEL_MMU_VIRTIO_BLK_H */
