// PLAN-126 single-core diagnostic. No I/O or scheduler calls in the spin.
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "esp_app_desc.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

_Static_assert(CONFIG_FREERTOS_NUMBER_OF_CORES == 1 && configUSE_PREEMPTION,
               "requires preemptive CPU0-only scheduling");
#if CONFIG_IDF_TARGET_ESP32P4
_Static_assert(configTICK_RATE_HZ == 1000 && CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ == 360,
               "unexpected control clock");
#else
_Static_assert(configTICK_RATE_HZ == 1000 && CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ == 160,
               "unexpected control clock");
#endif
#if defined(__riscv) && !defined(__riscv_atomic)
/* Single-core RV32IMC (ESP32-C3) lacks the A extension; aligned 32-bit lw/sw
 * loads/stores are single-instruction and never call a lock helper. */
static volatile uint32_t spins, sent;
static inline uint32_t load_relaxed(volatile uint32_t *p) { return *p; }
static inline uint32_t load_acquire(volatile uint32_t *p) {
    uint32_t v = *p;
    __asm__ volatile("" ::: "memory");
    return v;
}
static inline void store_relaxed(volatile uint32_t *p, uint32_t v) { *p = v; }
static inline void store_release(volatile uint32_t *p, uint32_t v) {
    __asm__ volatile("" ::: "memory");
    *p = v;
}
#else
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "spin must use lock-free loads/stores");
static atomic_uint spins, sent;
static inline uint32_t load_relaxed(atomic_uint *p) {
    return atomic_load_explicit(p, memory_order_relaxed);
}
static inline uint32_t load_acquire(atomic_uint *p) {
    return atomic_load_explicit(p, memory_order_acquire);
}
static inline void store_relaxed(atomic_uint *p, uint32_t v) {
    atomic_store_explicit(p, v, memory_order_relaxed);
}
static inline void store_release(atomic_uint *p, uint32_t v) {
    atomic_store_explicit(p, v, memory_order_release);
}
#endif

#define CHECK(test) do { if (!(test)) { \
    printf("OS126 BASE FAIL line=%d\n", __LINE__); abort(); \
} } while (0)

static StaticTask_t low_tcb, high_tcb;
static StackType_t low_stack[4096], high_stack[4096];
static StaticQueue_t queue_storage;
static uint8_t items[2 * sizeof(uint32_t)];
static QueueHandle_t queue;
static TaskHandle_t low_task;

static void high(void *arg)
{
    uint32_t value;
    CHECK(xQueueReceive(queue, &value, 0) == errQUEUE_EMPTY);
    xTaskNotifyGive(low_task);
    TickType_t start = xTaskGetTickCount();
    CHECK(xQueueReceive(queue, &value, 20) == errQUEUE_EMPTY);
    CHECK(xTaskGetTickCount() - start >= 20);
    CHECK(load_relaxed(&spins) != 0);

    value = 11;
    CHECK(xQueueSend(queue, &value, 0) == pdPASS);
    value = 22;
    CHECK(xQueueSend(queue, &value, 0) == pdPASS);
    value = 33;
    CHECK(xQueueSend(queue, &value, 0) == errQUEUE_FULL);
    store_release(&sent, 1);
    vTaskSuspend(NULL);
    abort();
}

static void low(void *arg)
{
    CHECK(ulTaskNotifyTake(pdTRUE, portMAX_DELAY) == 1);
    volatile uint32_t stack_guard = 0xc001cafe;
    uint32_t live = 0x12345678;
    unsigned n = 0;
    while (!load_acquire(&sent)) {
        // Keep a known word live across the tick, independent of the stack guard.
#ifdef __XTENSA__
        __asm__ volatile ("" : "+a"(live));
#else
        __asm__ volatile ("" : "+r"(live));
#endif
        store_relaxed(&spins, ++n);
    }
    CHECK(live == 0x12345678 && stack_guard == 0xc001cafe);
    uint32_t value;
    CHECK(xQueueReceive(queue, &value, 0) == pdPASS && value == 11);
    CHECK(xQueueReceive(queue, &value, 0) == pdPASS && value == 22);
    CHECK(xQueueReceive(queue, &value, 0) == errQUEUE_EMPTY);
    puts("OS126 BASE events=empty,low_busy,high_timeout,full,low_resume,fifo_11_22,empty");
    puts("OS126 BASE PASS");
    vTaskSuspend(NULL);
    abort();
}

void app_main(void)
{
    printf("OS126 BASE ELF=%s\n", esp_app_get_elf_sha256_str());
    queue = xQueueCreateStatic(2, sizeof(uint32_t), items, &queue_storage);
    CHECK(queue);
    low_task = xTaskCreateStatic(low, "low", sizeof(low_stack), NULL, 2, low_stack, &low_tcb);
    CHECK(low_task);
    CHECK(xTaskCreateStatic(high, "high", sizeof(high_stack), NULL, 4, high_stack, &high_tcb));
}
