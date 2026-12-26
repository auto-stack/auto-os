#ifndef AUTOOS_OBSERVE_H
#define AUTOOS_OBSERVE_H

#include <stdint.h>

extern volatile int32_t last_id, last_priority;
extern volatile uint32_t observations;
int32_t port_observe(int32_t id, int32_t priority);

extern volatile uint32_t port_fault;
int32_t port_load(int32_t slot, int32_t unused);
int32_t port_store(int32_t slot, int32_t value);

#endif
