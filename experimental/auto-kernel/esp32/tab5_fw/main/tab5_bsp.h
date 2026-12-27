/* M5Stack Tab5 (ESP32-P4NRW32 + ESP32-C6-MINI-1U) Board Support Package.
 *
 * Covers:
 *  - I2C0 master bus (GPIO 31 SDA, GPIO 32 SCL, 400 kHz)
 *  - PI4IOE5V6408 I/O expanders (0x43 LCD_RST/TP_RST/EXT5V, 0x44 WLAN_PWR/USB5V)
 *  - ESP32-P4 internal LDO channel 3 (2500 mV) for MIPI-DSI PHY
 *  - 2-lane MIPI-DSI DPI 720x1280 RGB565 dual PSRAM framebuffers + DMA2D
 *  - Auto-detected panel/touch revision: ILI9881C + GT911 (0x14/0x5D) vs ST7123 TDDI (0x55)
 *  - ESP32-P4 hardware PPA SRM 90-degree rotation (1280x720 landscape -> 720x1280 portrait)
 *  - LEDC PWM backlight on GPIO 22
 *  - NVS settings persistence + ESP32-C6 SDIO2 pin definitions */
#ifndef TAB5_BSP_H
#define TAB5_BSP_H

#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"
#include "lvgl.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Physical portrait panel vs logical landscape AutoUI canvas */
#define TAB5_LCD_PHYS_W         720
#define TAB5_LCD_PHYS_H         1280
#define TAB5_LCD_LOGICAL_W      1280
#define TAB5_LCD_LOGICAL_H      720

/* Shared Internal I2C0 Bus */
#define TAB5_I2C_PORT           0
#define TAB5_I2C_SDA_GPIO       31
#define TAB5_I2C_SCL_GPIO       32
#define TAB5_I2C_FREQ_HZ        400000

/* PI4IOE5V6408 I/O Expanders */
#define TAB5_PI4IOE1_ADDR       0x43
#define TAB5_PI4IOE2_ADDR       0x44
#define TAB5_E1_WIFI_ANT_BIT    (1u << 0)
#define TAB5_E1_SPK_EN_BIT      (1u << 1)
#define TAB5_E1_EXT5V_EN_BIT    (1u << 2)
#define TAB5_E1_LCD_RST_BIT     (1u << 4)
#define TAB5_E1_TP_RST_BIT      (1u << 5)
#define TAB5_E1_CAM_RST_BIT     (1u << 6)
#define TAB5_E2_WLAN_PWR_BIT    (1u << 0)
#define TAB5_E2_USB5V_EN_BIT    (1u << 3)

/* MIPI-DSI PHY LDO & Backlight PWM */
#define TAB5_MIPI_LDO_CHAN      3
#define TAB5_MIPI_LDO_MV        2500
#define TAB5_LCD_BL_GPIO        22

/* Capacitive Touch I2C Addresses */
#define TAB5_TOUCH_GT911_ADDR1  0x14
#define TAB5_TOUCH_GT911_ADDR2  0x5D
#define TAB5_TOUCH_ST7123_ADDR  0x55

/* ESP32-C6 Companion SDIO2 Pins (for Phase 2 Wi-Fi/BLE Hosted) */
#define TAB5_C6_SDIO_CLK_GPIO   12
#define TAB5_C6_SDIO_CMD_GPIO   13
#define TAB5_C6_SDIO_D0_GPIO    11
#define TAB5_C6_SDIO_D1_GPIO    10
#define TAB5_C6_SDIO_D2_GPIO    9
#define TAB5_C6_SDIO_D3_GPIO    8
#define TAB5_C6_RST_GPIO        15

typedef enum {
    TAB5_PANEL_UNKNOWN = 0,
    TAB5_PANEL_ILI9881C_GT911 = 1,
    TAB5_PANEL_ST7123_TDDI = 2,
} tab5_panel_rev_t;

typedef struct {
    bool dark_mode;
    int32_t active_app;
    uint8_t backlight_pct;
} tab5_settings_t;

typedef struct {
    tab5_panel_rev_t panel_rev;
    uint8_t touch_addr;
    bool has_pi4ioe1;
    bool has_pi4ioe2;
    bool display_ready;
    bool touch_ready;
    bool ppa_ready;
} tab5_hw_info_t;

/* Initialize Tab5 board hardware (I2C, PI4IOE, LDO, MIPI-DSI, PPA, touch, backlight). */
esp_err_t tab5_bsp_init(tab5_hw_info_t *out_info);

/* Create LVGL v9.2.2 1280x720 landscape display backed by ESP32-P4 PPA 90-deg rotation. */
lv_display_t *tab5_bsp_lvgl_display_create(void);

/* Create LVGL v9.2.2 touch pointer input device (GT911 or ST7123, auto-mapped to 1280x720). */
lv_indev_t *tab5_bsp_lvgl_touch_create(void);

/* Set LCD backlight brightness percentage [0..100] via LEDC GPIO 22. */
void tab5_bsp_set_backlight(uint8_t percent);

/* Load / save persistent AutoOS Tab5 settings in NVS ("autoos_tab5"). */
void tab5_nvs_load_settings(tab5_settings_t *settings);
void tab5_nvs_save_settings(const tab5_settings_t *settings);

#ifdef __cplusplus
}
#endif

#endif /* TAB5_BSP_H */
