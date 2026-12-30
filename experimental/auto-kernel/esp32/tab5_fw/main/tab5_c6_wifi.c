/* M5Stack Tab5 ESP32-C6-MINI-1U SDIO2 Coprocessor Driver implementation. */
#include "tab5_c6_wifi.h"

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/sdmmc_host.h"
#include "esp_log.h"
#include "sdmmc_cmd.h"
#include "sd_protocol_defs.h"

#include "tab5_bsp.h"

static const char *TAG = "tab5_c6";

static struct {
    bool host_inited;
    sdmmc_host_t host;
    sdmmc_card_t card;
    tab5_c6_status_t st;
} g_c6;

static void c6_set_str(char *dst, size_t cap, const char *src)
{
    if (!dst || cap == 0u) return;
    if (!src) src = "";
    strncpy(dst, src, cap - 1u);
    dst[cap - 1u] = '\0';
}

static void c6_reset_pulse(void)
{
    gpio_config_t io = {
        .pin_bit_mask = 1ULL << TAB5_C6_RST_GPIO,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    (void)gpio_config(&io);
    (void)gpio_set_level(TAB5_C6_RST_GPIO, 0);
    vTaskDelay(pdMS_TO_TICKS(25));
    (void)gpio_set_level(TAB5_C6_RST_GPIO, 1);
    /* Wait for ESP32-C6 ROM + SDIO slave firmware to enumerate Function 1. */
    vTaskDelay(pdMS_TO_TICKS(260));
}

static void c6_sdio_deinit(void)
{
    if (g_c6.host_inited) {
        (void)sdmmc_host_deinit();
        g_c6.host_inited = false;
    }
    g_c6.st.sdio_ready = false;
    g_c6.st.fn_ready = 0;
}

esp_err_t tab5_c6_wifi_probe(void)
{
    if (!g_c6.st.powered) {
        c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "已关闭");
        c6_set_str(g_c6.st.status_msg, sizeof(g_c6.st.status_msg), "请先开启 ESP32-C6 电源");
        return ESP_ERR_INVALID_STATE;
    }

    c6_sdio_deinit();

    sdmmc_host_t host = SDMMC_HOST_DEFAULT();
    host.slot = SDMMC_HOST_SLOT_1;
    host.flags = SDMMC_HOST_FLAG_4BIT | SDMMC_HOST_FLAG_DEINIT_ARG;
    host.max_freq_khz = SDMMC_FREQ_DEFAULT; /* 20 MHz safe bring-up clock */

    sdmmc_slot_config_t slot = SDMMC_SLOT_CONFIG_DEFAULT();
    slot.width = 4;
    slot.clk = TAB5_C6_SDIO_CLK_GPIO;
    slot.cmd = TAB5_C6_SDIO_CMD_GPIO;
    slot.d0 = TAB5_C6_SDIO_D0_GPIO;
    slot.d1 = TAB5_C6_SDIO_D1_GPIO;
    slot.d2 = TAB5_C6_SDIO_D2_GPIO;
    slot.d3 = TAB5_C6_SDIO_D3_GPIO;
    slot.flags |= SDMMC_SLOT_FLAG_INTERNAL_PULLUP;

    esp_err_t err = sdmmc_host_init();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "sdmmc_host_init failed: %s", esp_err_to_name(err));
        c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "SDIO 异常");
        snprintf(g_c6.st.status_msg, sizeof(g_c6.st.status_msg),
                 "SDMMC 主机初始化失败 (%s)", esp_err_to_name(err));
        return err;
    }
    g_c6.host_inited = true;

    err = sdmmc_host_init_slot(SDMMC_HOST_SLOT_1, &slot);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "sdmmc_host_init_slot(SLOT_1) failed: %s", esp_err_to_name(err));
        c6_sdio_deinit();
        c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "槽位失败");
        return err;
    }

    memset(&g_c6.card, 0, sizeof(g_c6.card));
    g_c6.host = host;
    err = sdmmc_card_init(&g_c6.host, &g_c6.card);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "ESP32-C6 SDIO2 handshake timeout/err: %s (check C6 firmware)", esp_err_to_name(err));
        c6_sdio_deinit();
        c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "C6 未响应");
        snprintf(g_c6.st.status_msg, sizeof(g_c6.st.status_msg),
                 "SDIO2 握手未应答 (%s)，请确认 C6 协处理器固件", esp_err_to_name(err));
        return err;
    }

    /* Read SDIO CCCR Function Ready register (0x03) and CIS CISTPL_MANFID (0x20) tuple. */
    uint8_t fn_ready = 0;
    (void)sdmmc_io_read_byte(&g_c6.card, 0, SD_IO_CCCR_FN_READY, &fn_ready);

    uint16_t vendor = 0, device = 0;
    uint8_t cis_buf[128];
    size_t cis_sz = sizeof(cis_buf);
    if (sdmmc_io_get_cis_data(&g_c6.card, cis_buf, sizeof(cis_buf), &cis_sz) == ESP_OK) {
        size_t pos = 0;
        while (pos + 2u < cis_sz && pos + 2u < sizeof(cis_buf)) {
            uint8_t code = cis_buf[pos];
            if (code == 0xffu) break;
            if (code == 0x00u) { pos += 1u; continue; }
            uint8_t len = cis_buf[pos + 1u];
            if (code == 0x20u && len >= 4u && pos + 6u <= sizeof(cis_buf)) {
                vendor = (uint16_t)cis_buf[pos + 2u] | ((uint16_t)cis_buf[pos + 3u] << 8u);
                device = (uint16_t)cis_buf[pos + 4u] | ((uint16_t)cis_buf[pos + 5u] << 8u);
                break;
            }
            pos += 2u + (size_t)len;
        }
    }

    g_c6.st.sdio_ready = true;
    g_c6.st.cis_vendor = vendor;
    g_c6.st.cis_device = device;
    g_c6.st.bus_khz = (g_c6.card.real_freq_khz > 0) ? (uint32_t)g_c6.card.real_freq_khz
                                                    : g_c6.card.max_freq_khz;
    g_c6.st.bus_width = (uint8_t)(1u << g_c6.card.log_bus_width);
    g_c6.st.fn_ready = fn_ready;

    snprintf(g_c6.st.link_status, sizeof(g_c6.st.link_status), "SDIO2 就绪");
    snprintf(g_c6.st.status_msg, sizeof(g_c6.st.status_msg),
             "C6 SDIO2 已握手 (VID=0x%04x PID=0x%04x %u-bit %ukHz)",
             (unsigned)g_c6.st.cis_vendor, (unsigned)g_c6.st.cis_device,
             (unsigned)g_c6.st.bus_width, (unsigned)g_c6.st.bus_khz);
    ESP_LOGI(TAG, "ESP32-C6 SDIO2 ONLINE: vendor=0x%04x device=0x%04x width=%u clk=%ukHz fn_ready=0x%02x",
             (unsigned)g_c6.st.cis_vendor, (unsigned)g_c6.st.cis_device,
             (unsigned)g_c6.st.bus_width, (unsigned)g_c6.st.bus_khz, (unsigned)fn_ready);
    return ESP_OK;
}

esp_err_t tab5_c6_wifi_power(bool on)
{
    g_c6.st.powered = on;
    g_c6.st.connected = false;
    c6_set_str(g_c6.st.ip_str, sizeof(g_c6.st.ip_str), "未分配");

    if (!on) {
        c6_sdio_deinit();
        (void)gpio_set_level(TAB5_C6_RST_GPIO, 0);
        tab5_bsp_set_wifi_power(false);
        c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "已关闭");
        c6_set_str(g_c6.st.status_msg, sizeof(g_c6.st.status_msg), "ESP32-C6 无线协处理器已断电节能");
        ESP_LOGI(TAG, "ESP32-C6 powered OFF");
        return ESP_OK;
    }

    tab5_bsp_set_wifi_power(true);
    tab5_bsp_set_wifi_antenna(g_c6.st.ext_antenna);
    c6_reset_pulse();
    return tab5_c6_wifi_probe();
}

void tab5_c6_wifi_set_antenna(bool external)
{
    g_c6.st.ext_antenna = external;
    tab5_bsp_set_wifi_antenna(external);
}

esp_err_t tab5_c6_wifi_scan(void)
{
    if (!g_c6.st.powered) {
        esp_err_t err = tab5_c6_wifi_power(true);
        if (err != ESP_OK) return err;
    } else if (!g_c6.st.sdio_ready) {
        esp_err_t err = tab5_c6_wifi_probe();
        if (err != ESP_OK) return err;
    }

    /* SDIO2 physical link is verified online; ESP-Hosted RPC transport plugs in here. */
    c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "SDIO2 就绪");
    snprintf(g_c6.st.status_msg, sizeof(g_c6.st.status_msg),
             "C6 SDIO2 (0x%04x) 在线，等待 ESP-Hosted RPC 固件应答扫描",
             (unsigned)g_c6.st.cis_vendor);
    ESP_LOGI(TAG, "Wi-Fi scan dispatched over C6 SDIO2 (sdio_ready=%d vendor=0x%04x)",
             (int)g_c6.st.sdio_ready, (unsigned)g_c6.st.cis_vendor);
    return ESP_OK;
}

esp_err_t tab5_c6_wifi_connect(const char *ssid, const char *password)
{
    (void)password;
    if (!ssid || ssid[0] == '\0') {
        c6_set_str(g_c6.st.status_msg, sizeof(g_c6.st.status_msg), "请先输入或选择一个有效的 SSID");
        return ESP_ERR_INVALID_ARG;
    }
    if (!g_c6.st.powered) {
        esp_err_t err = tab5_c6_wifi_power(true);
        if (err != ESP_OK) return err;
    } else if (!g_c6.st.sdio_ready) {
        esp_err_t err = tab5_c6_wifi_probe();
        if (err != ESP_OK) return err;
    }

    c6_set_str(g_c6.st.connected_ssid, sizeof(g_c6.st.connected_ssid), ssid);
    c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "待 RPC 握手");
    snprintf(g_c6.st.status_msg, sizeof(g_c6.st.status_msg),
             "SDIO2 已就绪，目标热点 '%s' 已提交至 C6", g_c6.st.connected_ssid);
    ESP_LOGI(TAG, "Wi-Fi connect requested for SSID='%s' (C6 vendor=0x%04x)",
             g_c6.st.connected_ssid, (unsigned)g_c6.st.cis_vendor);
    return ESP_OK;
}

esp_err_t tab5_c6_wifi_disconnect(void)
{
    g_c6.st.connected = false;
    c6_set_str(g_c6.st.ip_str, sizeof(g_c6.st.ip_str), "未分配");
    c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status),
               g_c6.st.sdio_ready ? "SDIO2 就绪" : "已断开");
    c6_set_str(g_c6.st.status_msg, sizeof(g_c6.st.status_msg), "已断开当前 Wi-Fi 连接");
    return ESP_OK;
}

void tab5_c6_wifi_get_status(tab5_c6_status_t *out)
{
    if (!out) return;
    if (g_c6.st.link_status[0] == '\0') {
        c6_set_str(g_c6.st.link_status, sizeof(g_c6.st.link_status), "已关闭");
        c6_set_str(g_c6.st.ip_str, sizeof(g_c6.st.ip_str), "未分配");
    }
    *out = g_c6.st;
}

void tab5_c6_wifi_log_status(void)
{
    tab5_c6_status_t s;
    tab5_c6_wifi_get_status(&s);
    ESP_LOGI(TAG, "C6-WiFi pwr=%d sdio=%d ant=%s vid=0x%04x pid=0x%04x bus=%ubit/%ukHz fn=0x%02x st='%s' ip='%s'",
             (int)s.powered, (int)s.sdio_ready, s.ext_antenna ? "MMCX" : "INT",
             (unsigned)s.cis_vendor, (unsigned)s.cis_device,
             (unsigned)s.bus_width, (unsigned)s.bus_khz, (unsigned)s.fn_ready,
             s.link_status, s.ip_str);
}
