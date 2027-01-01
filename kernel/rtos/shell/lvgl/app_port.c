/* Portable C backing store for core/app_shell.at (Linux/Windows host & ESP32-P4/C6/S3). */
#include "app_port.h"
#include "observe.h"

static int32_t app_slots[APP_TOTAL_SLOTS];
volatile int32_t app_port_fault;
volatile uint32_t app_nv_commits;
static tab5_nv_commit_fn commit_hook;

void app_port_reset_ram(void)
{
    for (int i = 0; i < APP_RAM_SLOTS; ++i) app_slots[i] = 0;
    app_port_fault = 0;
}

void app_port_set_nvram(const int32_t record[APP_NV_WORDS])
{
    for (int i = 0; i < APP_NV_WORDS; ++i) app_slots[APP_NV_BASE + i] = record[i];
}

void app_port_get_nvram(int32_t record[APP_NV_WORDS])
{
    for (int i = 0; i < APP_NV_WORDS; ++i) record[i] = app_slots[APP_NV_BASE + i];
}

void app_port_set_commit_hook(tab5_nv_commit_fn hook)
{
    commit_hook = hook;
}

int32_t port_load(int32_t slot, int32_t unused)
{
    (void)unused;
    if (slot < 0 || slot >= APP_TOTAL_SLOTS) {
        app_port_fault = 1;
        return -4;
    }
    return app_slots[slot];
}

int32_t port_store(int32_t slot, int32_t value)
{
    if (slot < 0 || slot >= APP_TOTAL_SLOTS) {
        app_port_fault = 1;
        return -4;
    }
    app_slots[slot] = value;
    return value;
}

int32_t port_observe(int32_t op, int32_t arg)
{
    (void)arg;
    if (op == 1) {
        ++app_nv_commits;
        if (commit_hook) return commit_hook(&app_slots[APP_NV_BASE]);
        return 0;
    }
    return 0;
}
