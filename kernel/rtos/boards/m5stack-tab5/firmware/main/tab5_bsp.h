/* M5Stack Tab5 (ESP32-P4NRW32 + ESP32-C6-MINI-1U) Full Board Support Package.
 *
 * Covers:
 *  - I2C0 master bus (GPIO 31 SDA, GPIO 32 SCL, 400 kHz)
 *  - PI4IOE5V6408 I/O expanders (0x43 LCD_RST/TP_RST/SPK_EN/EXT5V, 0x44 WLAN_PWR/USB5V)
 *  - ESP32-P4 internal LDO channel 3 (2500 mV) for MIPI-DSI PHY
 *  - 2-lane MIPI-DSI DPI 720x1280 RGB565 dual PSRAM framebuffers + DMA2D
 *  - Auto-detected panel/touch revision: ILI9881C + GT911 (0x14/0x5D) vs ST7123 TDDI (0x55)
 *  - ESP32-P4 hardware PPA SRM 90/270-degree rotation (auto-flipped by BMI270 IMU)
 *  - LEDC PWM backlight on GPIO 22
 *  - Multi-peripheral I2C0 drivers: BMI270 IMU (0x68), RX8130CE RTC (0x32),
 *    INA226 Battery Monitor (0x41), ES8388 Audio Codec (0x10) + NS4150 Amp
 *  - NVS settings persistence + ESP32-C6 SDIO2 & MicroSD pin definitions */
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

/* Board Peripheral I2C0 7-bit Addresses */
#define TAB5_TOUCH_GT911_ADDR1  0x14
#define TAB5_TOUCH_GT911_ADDR2  0x5D
#define TAB5_TOUCH_ST7123_ADDR  0x55
#define TAB5_IMU_BMI270_ADDR    0x68
#define TAB5_RTC_RX8130_ADDR    0x32
#define TAB5_BATT_INA226_ADDR   0x41
#define TAB5_AUDIO_ES8388_ADDR  0x10

/* MIPI-DSI PHY LDO & Backlight PWM */
#define TAB5_MIPI_LDO_CHAN      3
#define TAB5_MIPI_LDO_MV        2500
#define TAB5_LCD_BL_GPIO        22

/* ESP32-C6 Companion SDIO2 Pins */
#define TAB5_C6_SDIO_CLK_GPIO   12
#define TAB5_C6_SDIO_CMD_GPIO   13
#define TAB5_C6_SDIO_D0_GPIO    11
#define TAB5_C6_SDIO_D1_GPIO    10
#define TAB5_C6_SDIO_D2_GPIO    9
#define TAB5_C6_SDIO_D3_GPIO    8
#define TAB5_C6_RST_GPIO        15

/* MicroSD SDMMC Slot Pins */
#define TAB5_SD_CLK_GPIO        43
#define TAB5_SD_CMD_GPIO        44
#define TAB5_SD_D0_GPIO         39
#define TAB5_SD_D1_GPIO         40
#define TAB5_SD_D2_GPIO         41
#define TAB5_SD_D3_GPIO         42

typedef enum {
    TAB5_PANEL_UNKNOWN = 0,
    TAB5_PANEL_ILI9881C_GT911 = 1,
    TAB5_PANEL_ST7123_TDDI = 2,
} tab5_panel_rev_t;

typedef struct {
    bool dark_mode;
    bool solarized;
    bool auto_rotate;
    bool wifi_on;
    bool wifi_ext_ant;
    int32_t active_app;
    uint8_t backlight_pct;
    uint8_t volume_pct;
    char wifi_ssid[33];
} tab5_settings_t;

typedef struct {
    tab5_panel_rev_t panel_rev;
    uint8_t touch_addr;
    bool has_pi4ioe1;
    bool has_pi4ioe2;
    bool has_bmi270;
    bool has_rx8130;
    bool has_ina226;
    bool has_es8388;
    bool display_ready;
    bool touch_ready;
    bool ppa_ready;
} tab5_hw_info_t;

typedef struct {
    bool rtc_valid;
    int32_t hh;
    int32_t mm;
    int32_t ss;
    bool batt_valid;
    int32_t batt_mv;
    int32_t batt_pct;
    bool imu_valid;
    int32_t pitch_deg;
    int32_t roll_deg;
    bool inverted_landscape;
} tab5_sensors_t;

/* Initialize Tab5 hardware (I2C, PI4IOE, MIPI-DSI, PPA, touch, IMU, RTC, Battery, Audio, Backlight). */
esp_err_t tab5_bsp_init(tab5_hw_info_t *out_info);

/* Create LVGL v9.2.2 1280x720 landscape display backed by ESP32-P4 PPA hardware rotation. */
lv_display_t *tab5_bsp_lvgl_display_create(void);

/* Create LVGL v9.2.2 touch pointer input device (GT911 or ST7123, auto-mapped to landscape). */
lv_indev_t *tab5_bsp_lvgl_touch_create(void);

/* Set LCD backlight brightness percentage [0..100] via LEDC GPIO 22. */
void tab5_bsp_set_backlight(uint8_t percent);

/* Set speaker volume [0..100] via ES8388 DAC + PI4IOE1.P1 NS4150 amp enable. */
void tab5_bsp_set_volume(uint8_t percent);

/* Enable/disable ESP32-C6 wireless companion power rail via PI4IOE2.P0. */
void tab5_bsp_set_wifi_power(bool on);

/* Switch ESP32-C6 Wi-Fi antenna between internal 3D (false) and external MMCX (true) via PI4IOE1.P0. */
void tab5_bsp_set_wifi_antenna(bool external);

/* Enable/disable BMI270 180-degree landscape auto-rotation via hardware PPA. */
void tab5_bsp_set_auto_rotate(bool enable);

/* Poll onboard BMI270 IMU, RX8130CE RTC, and INA226 battery monitor. */
void tab5_bsp_poll_sensors(tab5_sensors_t *out);

/* Hardware Bring-up Diagnostics:
 * - Full I2C0 bus scan (0x08..0x77) printing every ACKed chip name to console.
 * - MIPI-DSI DPI hardware test pattern: 0=UI(NONE), 1=Vertical Bars, 2=Horizontal Bars, 3=BER.
 * - Toggle 180-degree landscape orientation manually for display/touch alignment checks. */
int tab5_bsp_i2c_scan(void);
esp_err_t tab5_bsp_set_test_pattern(int mode);
void tab5_bsp_toggle_orientation(void);

/* Load / save persistent AutoOS Tab5 settings in NVS ("autoos_tab5"). */
void tab5_nvs_load_settings(tab5_settings_t *settings);
void tab5_nvs_save_settings(const tab5_settings_t *settings);

#ifdef __cplusplus
}
#endif

#endif /* TAB5_BSP_H */
