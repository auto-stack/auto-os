/* AutoKernel MMU ARM64: VirtIO-MMIO v2 Modern Input Driver (Keyboard / Tablet). */
#ifndef AUTOKERNEL_MMU_VIRTIO_INPUT_H
#define AUTOKERNEL_MMU_VIRTIO_INPUT_H

#include <stdint.h>
#include "autokernel/ak_types.h"

typedef struct {
    uint16_t type;
    uint16_t code;
    uint32_t value;
} __attribute__((packed)) ak_input_event_t;

ak_status_t virtio_input_init(void);
int         virtio_input_is_ready(void);
int         virtio_input_poll(ak_input_event_t *out);

extern volatile uint64_t g_input_events_rx;

#endif /* AUTOKERNEL_MMU_VIRTIO_INPUT_H */
