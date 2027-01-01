/* M5Stack Tab5 ESP32-C6-MINI-1U Wireless Coprocessor Driver (SDIO2 + Reset + Antenna).
 *
 * Manages the physical ESP32-P4 <-> ESP32-C6 interconnect on M5Stack Tab5:
 *   - Power rail: PI4IOE2.P0 (WLAN_PWR_BIT)
 *   - RF antenna switch: PI4IOE1.P0 (Internal 3D vs External MMCX)
 *   - Reset GPIO: GPIO 15 (active-low reset pulse + C6 SDIO slave boot settle)
 *   - SDIO2 4-bit host (SDMMC_HOST_SLOT_1): CLK=12, CMD=13, D0=11, D1=10, D2=9, D3=8
 *   - Probes real SDIO CCCR / CIS vendor/device ID (Espressif 0x0092) and Function 1 readiness. */
#ifndef TAB5_C6_WIFI_H
#define TAB5_C6_WIFI_H

#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    bool powered;
    bool sdio_ready;
    bool ext_antenna;
    bool connected;
    uint16_t cis_vendor;
    uint16_t cis_device;
    uint32_t bus_khz;
    uint8_t bus_width;
    uint8_t fn_ready;
    int32_t rssi_dbm;
    char link_status[32];
    char ip_str[24];
    char status_msg[96];
    char connected_ssid[33];
} tab5_c6_status_t;

/* Power on/off ESP32-C6, pulse GPIO 15 reset, and run SDIO2 4-bit handshake when powering on. */
esp_err_t tab5_c6_wifi_power(bool on);

/* Re-probe ESP32-C6 SDIO2 slave (returns ESP_OK if C6 responds with valid SDIO CIS/CCCR). */
esp_err_t tab5_c6_wifi_probe(void);

/* Switch RF antenna path (false=Internal 3D, true=External MMCX). */
void tab5_c6_wifi_set_antenna(bool external);

/* Trigger Wi-Fi scan / connect / disconnect through the ESP32-C6 coprocessor link. */
esp_err_t tab5_c6_wifi_scan(void);
esp_err_t tab5_c6_wifi_connect(const char *ssid, const char *password);
esp_err_t tab5_c6_wifi_disconnect(void);

/* Read current immutable status snapshot for AutoOS v2 Task 5 -> AppModel sync & CLI diagnostics. */
void tab5_c6_wifi_get_status(tab5_c6_status_t *out);

/* Print detailed ESP32-C6 SDIO2 & Wi-Fi diagnostics to console. */
void tab5_c6_wifi_log_status(void);

#ifdef __cplusplus
}
#endif

#endif /* TAB5_C6_WIFI_H */
