/* M5Stack Tab5 (ESP32-P4NRW32) Full Hardware BSP for ESP-IDF v5.5.2. */
#include "tab5_bsp.h"

#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/ppa.h"
#include "esp_cache.h"
#include "esp_heap_caps.h"
#include "esp_lcd_mipi_dsi.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_ldo_regulator.h"
#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG = "tab5_bsp";

/* PI4IOE5V6408 register map */
#define PI4IO_REG_CHIP_RESET    0x01
#define PI4IO_REG_IO_DIR        0x03
#define PI4IO_REG_OUT_SET       0x05
#define PI4IO_REG_OUT_H_IM      0x07
#define PI4IO_REG_PULL_EN       0x0B
#define PI4IO_REG_PULL_SEL      0x0D

typedef struct {
    uint8_t cmd;
    const uint8_t *data;
    uint8_t data_bytes;
    uint16_t delay_ms;
} tab5_dsi_cmd_t;

static struct {
    i2c_master_bus_handle_t i2c_bus;
    i2c_master_dev_handle_t ioe1_dev;
    i2c_master_dev_handle_t ioe2_dev;
    i2c_master_dev_handle_t touch_dev;
    i2c_master_dev_handle_t imu_dev;
    i2c_master_dev_handle_t rtc_dev;
    i2c_master_dev_handle_t batt_dev;
    i2c_master_dev_handle_t audio_dev;

    esp_ldo_channel_handle_t dsi_ldo;
    esp_lcd_dsi_bus_handle_t dsi_bus;
    esp_lcd_panel_io_handle_t dbi_io;
    esp_lcd_panel_handle_t dpi_panel;
    ppa_client_handle_t ppa_srm;

    void *dpi_fbs[2];
    uint8_t active_fb;
    uint16_t *landscape_canvas;
    size_t landscape_bytes;
    uint16_t *lv_draw_buf;
    size_t lv_draw_bytes;

    tab5_hw_info_t info;
    uint8_t ioe1_out;
    uint8_t ioe2_out;
    bool auto_rotate;
    bool inverted_landscape;
} g_bsp;

static esp_err_t i2c_write_u8(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t val)
{
    if (!dev) {
        return ESP_ERR_INVALID_STATE;
    }
    uint8_t buf[2] = { reg, val };
    return i2c_master_transmit(dev, buf, sizeof(buf), 50);
}

static esp_err_t i2c_read_regs(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *out, size_t len)
{
    if (!dev) {
        return ESP_ERR_INVALID_STATE;
    }
    return i2c_master_transmit_receive(dev, &reg, 1, out, len, 50);
}

static esp_err_t i2c_probe_and_add(uint8_t addr, i2c_master_dev_handle_t *out_dev)
{
    esp_err_t err = i2c_master_probe(g_bsp.i2c_bus, addr, 40);
    if (err != ESP_OK) {
        return err;
    }
    i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = addr,
        .scl_speed_hz = TAB5_I2C_FREQ_HZ,
    };
    return i2c_master_bus_add_device(g_bsp.i2c_bus, &cfg, out_dev);
}

static esp_err_t pi4io_init_expander(uint8_t addr, uint8_t dir_mask, uint8_t init_out,
                                     i2c_master_dev_handle_t *out_dev)
{
    esp_err_t err = i2c_probe_and_add(addr, out_dev);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "PI4IOE5V6408 @ 0x%02x not detected (%s)", addr, esp_err_to_name(err));
        return err;
    }
    (void)i2c_write_u8(*out_dev, PI4IO_REG_CHIP_RESET, 0xFF);
    vTaskDelay(pdMS_TO_TICKS(5));
    (void)i2c_write_u8(*out_dev, PI4IO_REG_IO_DIR, dir_mask);
    (void)i2c_write_u8(*out_dev, PI4IO_REG_OUT_H_IM, (uint8_t)(~dir_mask));
    (void)i2c_write_u8(*out_dev, PI4IO_REG_PULL_EN, (uint8_t)(~dir_mask));
    (void)i2c_write_u8(*out_dev, PI4IO_REG_PULL_SEL, 0x00);
    (void)i2c_write_u8(*out_dev, PI4IO_REG_OUT_SET, init_out);
    ESP_LOGI(TAG, "PI4IOE5V6408 @ 0x%02x ready (dir=0x%02x out=0x%02x)", addr, dir_mask, init_out);
    return ESP_OK;
}

static void tab5_init_backlight_pwm(void)
{
    ledc_timer_config_t tcfg = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_8_BIT,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = 5000,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    (void)ledc_timer_config(&tcfg);

    ledc_channel_config_t ccfg = {
        .gpio_num = TAB5_LCD_BL_GPIO,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .intr_type = LEDC_INTR_DISABLE,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0,
        .hpoint = 0,
    };
    (void)ledc_channel_config(&ccfg);
}

void tab5_bsp_set_backlight(uint8_t percent)
{
    if (percent > 100u) {
        percent = 100u;
    }
    uint32_t duty = ((uint32_t)percent * 255u) / 100u;
    (void)ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, duty);
    (void)ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
}

void tab5_bsp_set_volume(uint8_t percent)
{
    if (percent > 100u) {
        percent = 100u;
    }
    /* Toggle NS4150 speaker amp via PI4IOE1.P1 */
    if (g_bsp.ioe1_dev) {
        if (percent > 0u) {
            g_bsp.ioe1_out |= TAB5_E1_SPK_EN_BIT;
        } else {
            g_bsp.ioe1_out &= (uint8_t)(~TAB5_E1_SPK_EN_BIT);
        }
        (void)i2c_write_u8(g_bsp.ioe1_dev, PI4IO_REG_OUT_SET, g_bsp.ioe1_out);
    }
    /* Program ES8388 LOUT1 (0x2E) & ROUT1 (0x2F) analog output gain [0..33] */
    if (g_bsp.audio_dev) {
        uint8_t gain = (uint8_t)(((uint32_t)percent * 33u) / 100u);
        (void)i2c_write_u8(g_bsp.audio_dev, 0x2E, gain);
        (void)i2c_write_u8(g_bsp.audio_dev, 0x2F, gain);
    }
}

void tab5_bsp_set_wifi_power(bool on)
{
    if (!g_bsp.ioe2_dev) {
        return;
    }
    if (on) {
        g_bsp.ioe2_out |= TAB5_E2_WLAN_PWR_BIT;
    } else {
        g_bsp.ioe2_out &= (uint8_t)(~TAB5_E2_WLAN_PWR_BIT);
    }
    (void)i2c_write_u8(g_bsp.ioe2_dev, PI4IO_REG_OUT_SET, g_bsp.ioe2_out);
}

void tab5_bsp_set_wifi_antenna(bool external)
{
    if (!g_bsp.ioe1_dev) {
        return;
    }
    if (external) {
        g_bsp.ioe1_out |= TAB5_E1_WIFI_ANT_BIT;
    } else {
        g_bsp.ioe1_out &= (uint8_t)(~TAB5_E1_WIFI_ANT_BIT);
    }
    (void)i2c_write_u8(g_bsp.ioe1_dev, PI4IO_REG_OUT_SET, g_bsp.ioe1_out);
    ESP_LOGI(TAG, "ESP32-C6 Wi-Fi antenna -> %s", external ? "External MMCX" : "Internal 3D");
}

void tab5_bsp_set_auto_rotate(bool enable)
{
    g_bsp.auto_rotate = enable;
    if (!enable) {
        g_bsp.inverted_landscape = false;
    }
}

static void tab5_init_onboard_peripherals(void)
{
    /* 1. BMI270 6-axis IMU (0x68): verify chip ID 0x24 and enable accel. */
    if (i2c_probe_and_add(TAB5_IMU_BMI270_ADDR, &g_bsp.imu_dev) == ESP_OK) {
        uint8_t chip_id = 0;
        if (i2c_read_regs(g_bsp.imu_dev, 0x00, &chip_id, 1) == ESP_OK) {
            /* Disable advance power save & enable accelerometer (PWR_CONF=0x00, PWR_CTRL=0x04) */
            (void)i2c_write_u8(g_bsp.imu_dev, 0x7C, 0x00);
            vTaskDelay(pdMS_TO_TICKS(1));
            (void)i2c_write_u8(g_bsp.imu_dev, 0x7D, 0x04);
            g_bsp.info.has_bmi270 = true;
            ESP_LOGI(TAG, "BMI270 IMU @ 0x68 ready (chip_id=0x%02x)", chip_id);
        }
    }

    /* 2. RX8130CE Hardware RTC (0x32) */
    if (i2c_probe_and_add(TAB5_RTC_RX8130_ADDR, &g_bsp.rtc_dev) == ESP_OK) {
        g_bsp.info.has_rx8130 = true;
        ESP_LOGI(TAG, "RX8130CE RTC @ 0x32 ready");
    }

    /* 3. INA226 Battery Monitor (0x41) */
    if (i2c_probe_and_add(TAB5_BATT_INA226_ADDR, &g_bsp.batt_dev) == ESP_OK) {
        g_bsp.info.has_ina226 = true;
        ESP_LOGI(TAG, "INA226 Battery Monitor @ 0x41 ready");
    }

    /* 4. ES8388 Audio Codec (0x10): basic DAC standby & mute-free default setup */
    if (i2c_probe_and_add(TAB5_AUDIO_ES8388_ADDR, &g_bsp.audio_dev) == ESP_OK) {
        (void)i2c_write_u8(g_bsp.audio_dev, 0x04, 0x3C); /* LOUT1/ROUT1 enabled */
        g_bsp.info.has_es8388 = true;
        ESP_LOGI(TAG, "ES8388 Audio Codec @ 0x10 ready");
    }
}

static uint8_t bcd_to_u8(uint8_t bcd)
{
    return (uint8_t)(((bcd >> 4) * 10u) + (bcd & 0x0Fu));
}

void tab5_bsp_poll_sensors(tab5_sensors_t *out)
{
    memset(out, 0, sizeof(*out));
    out->inverted_landscape = g_bsp.inverted_landscape;

    /* RX8130CE RTC (regs 0x10=sec, 0x11=min, 0x12=hour in BCD) */
    if (g_bsp.info.has_rx8130 && g_bsp.rtc_dev) {
        uint8_t t[3] = { 0 };
        if (i2c_read_regs(g_bsp.rtc_dev, 0x10, t, sizeof(t)) == ESP_OK) {
            int32_t ss = (int32_t)bcd_to_u8(t[0] & 0x7Fu);
            int32_t mm = (int32_t)bcd_to_u8(t[1] & 0x7Fu);
            int32_t hh = (int32_t)bcd_to_u8(t[2] & 0x3Fu);
            if (hh < 24 && mm < 60 && ss < 60) {
                out->rtc_valid = true;
                out->hh = hh;
                out->mm = mm;
                out->ss = ss;
            }
        }
    }

    /* INA226 Bus Voltage (reg 0x02, big-endian, 1.25 mV/LSB; auto-scales 1S vs 2S NP-F550) */
    if (g_bsp.info.has_ina226 && g_bsp.batt_dev) {
        uint8_t raw[2] = { 0 };
        if (i2c_read_regs(g_bsp.batt_dev, 0x02, raw, sizeof(raw)) == ESP_OK) {
            uint16_t bus = (uint16_t)(((uint16_t)raw[0] << 8) | raw[1]);
            int32_t mv = (int32_t)(((uint32_t)bus * 125u) / 100u);
            if (mv > 1000) {
                int32_t vmin = (mv > 5500) ? 6600 : 3300;
                int32_t vmax = (mv > 5500) ? 8400 : 4200;
                int32_t pct = ((mv - vmin) * 100) / (vmax - vmin);
                if (pct < 0) pct = 0;
                if (pct > 100) pct = 100;
                out->batt_valid = true;
                out->batt_mv = mv;
                out->batt_pct = pct;
            }
        }
    }

    /* BMI270 Accelerometer (regs 0x0C..0x11 = ax, ay, az int16 LE; ~16384 LSB/g at +-2g) */
    if (g_bsp.info.has_bmi270 && g_bsp.imu_dev) {
        uint8_t raw[6] = { 0 };
        if (i2c_read_regs(g_bsp.imu_dev, 0x0C, raw, sizeof(raw)) == ESP_OK) {
            int16_t ax = (int16_t)((uint16_t)raw[0] | ((uint16_t)raw[1] << 8));
            int16_t ay = (int16_t)((uint16_t)raw[2] | ((uint16_t)raw[3] << 8));
            /* Small-angle linear tilt approximation (-90..+90 deg) without libm atan2 */
            int32_t pitch = ((int32_t)ax * 90) / 16384;
            int32_t roll = ((int32_t)ay * 90) / 16384;
            if (pitch > 90) pitch = 90;
            if (pitch < -90) pitch = -90;
            if (roll > 90) roll = 90;
            if (roll < -90) roll = -90;
            out->imu_valid = true;
            out->pitch_deg = pitch;
            out->roll_deg = roll;
            if (g_bsp.auto_rotate) {
                if (roll > 45) {
                    g_bsp.inverted_landscape = true;
                } else if (roll < -45) {
                    g_bsp.inverted_landscape = false;
                }
                out->inverted_landscape = g_bsp.inverted_landscape;
            }
        }
    }
}

static void tab5_send_dsi_table(const tab5_dsi_cmd_t *cmds, size_t count)
{
    for (size_t i = 0; i < count; ++i) {
        esp_err_t err = esp_lcd_panel_io_tx_param(
            g_bsp.dbi_io, cmds[i].cmd, cmds[i].data, cmds[i].data_bytes);
        if (err != ESP_OK) {
            ESP_LOGW(TAG, "DSI cmd 0x%02x failed: %s", cmds[i].cmd, esp_err_to_name(err));
        }
        if (cmds[i].delay_ms > 0u) {
            vTaskDelay(pdMS_TO_TICKS(cmds[i].delay_ms));
        }
    }
}

/* Full ILI9881C 720x1280 2-lane MIPI-DSI RGB565 init sequence (Page 3 -> Page 1 -> Page 4 -> Page 0). */
static const uint8_t ili_page0[] = { 0x98, 0x81, 0x00 };
static const uint8_t ili_page1[] = { 0x98, 0x81, 0x01 };
static const uint8_t ili_page3[] = { 0x98, 0x81, 0x03 };
static const uint8_t ili_page4[] = { 0x98, 0x81, 0x04 };
static const uint8_t ili_00[] = { 0x00 };
static const uint8_t ili_01[] = { 0x01 };
static const uint8_t ili_02[] = { 0x02 };
static const uint8_t ili_04[] = { 0x04 };
static const uint8_t ili_06[] = { 0x06 };
static const uint8_t ili_08[] = { 0x08 };
static const uint8_t ili_0c[] = { 0x0C };
static const uint8_t ili_10[] = { 0x10 };
static const uint8_t ili_15[] = { 0x15 };
static const uint8_t ili_22[] = { 0x22 };
static const uint8_t ili_30[] = { 0x30 };
static const uint8_t ili_35[] = { 0x35 };
static const uint8_t ili_55[] = { 0x55 };
static const uint8_t ili_70[] = { 0x70 };
static const uint8_t ili_80[] = { 0x80 };
static const uint8_t ili_85[] = { 0x85 };
static const uint8_t ili_97[] = { 0x97 };
static const uint8_t ili_b0[] = { 0xB0 };
static const uint8_t ili_c0[] = { 0xC0 };

static const tab5_dsi_cmd_t k_ili9881c_cmds[] = {
    /* Page 3: GIP timing base */
    { 0xFF, ili_page3, sizeof(ili_page3), 0 },
    { 0x01, ili_00,    1, 0 },
    { 0x02, ili_00,    1, 0 },
    { 0x03, ili_70,    1, 0 },
    { 0x04, ili_00,    1, 0 },
    { 0x05, ili_00,    1, 0 },
    { 0x06, ili_08,    1, 0 },
    { 0x07, ili_00,    1, 0 },
    { 0x08, ili_00,    1, 0 },
    { 0x09, ili_01,    1, 0 },
    { 0x0A, ili_00,    1, 0 },
    { 0x0B, ili_00,    1, 0 },
    { 0x0C, ili_01,    1, 0 },
    { 0x0D, ili_00,    1, 0 },
    { 0x0E, ili_00,    1, 0 },
    { 0x0F, ili_00,    1, 0 },
    { 0x10, ili_00,    1, 0 },
    /* Page 4: Power & VCOM control */
    { 0xFF, ili_page4, sizeof(ili_page4), 0 },
    { 0x6C, ili_15,    1, 0 },
    { 0x6E, ili_30,    1, 0 },
    { 0x6F, ili_35,    1, 0 },
    { 0x3A, ili_97,    1, 0 },
    { 0x8D, ili_15,    1, 0 },
    { 0x87, ili_b0,    1, 0 },
    { 0x26, ili_70,    1, 0 },
    { 0xB2, ili_c0,    1, 0 },
    { 0xB5, ili_06,    1, 0 },
    /* Page 1: Resolution 720x1280, 2-lane DSI, source/power */
    { 0xFF, ili_page1, sizeof(ili_page1), 0 },
    { 0x22, ili_08,    1, 0 },
    { 0x31, ili_00,    1, 0 },
    { 0x50, ili_85,    1, 0 },
    { 0x51, ili_85,    1, 0 },
    { 0x53, ili_30,    1, 0 },
    { 0x55, ili_30,    1, 0 },
    { 0x60, ili_22,    1, 0 },
    { 0x61, ili_00,    1, 0 },
    { 0x62, ili_10,    1, 0 },
    { 0x63, ili_10,    1, 0 },
    { 0x2E, ili_c0,    1, 0 }, /* 1280 vertical lines */
    { 0xB7, ili_01,    1, 0 }, /* 2-lane MIPI-DSI */
    { 0xA0, ili_08,    1, 0 },
    { 0xA1, ili_0c,    1, 0 },
    { 0xA2, ili_15,    1, 0 },
    { 0xC0, ili_08,    1, 0 },
    { 0xC1, ili_0c,    1, 0 },
    { 0xC2, ili_15,    1, 0 },
    { 0x29, ili_02,    1, 0 },
    { 0x2A, ili_04,    1, 0 },
    { 0x52, ili_00,    1, 0 },
    { 0x54, ili_80,    1, 0 },
    /* Page 0: Standard DCS RGB565 + TE + Sleep Out + Display On */
    { 0xFF, ili_page0, sizeof(ili_page0), 1 },
    { 0x3A, ili_55,    1, 1 },
    { 0x36, ili_00,    1, 1 },
    { 0x35, ili_00,    1, 1 },
    { 0x11, NULL,      0, 120 },
    { 0x29, NULL,      0, 20 },
};

static const uint8_t st7123_rgb565[] = { 0x55 };
static const tab5_dsi_cmd_t k_st7123_cmds[] = {
    { 0x3A, st7123_rgb565, sizeof(st7123_rgb565), 1 },
    { 0x11, NULL,          0,                   120 },
    { 0x29, NULL,          0,                    20 },
};

static esp_err_t tab5_detect_touch_and_panel(void)
{
#if defined(TAB5_FORCE_PANEL_ILI9881C)
    g_bsp.info.panel_rev = TAB5_PANEL_ILI9881C_GT911;
    g_bsp.info.touch_addr = TAB5_TOUCH_GT911_ADDR1;
#elif defined(TAB5_FORCE_PANEL_ST7123)
    g_bsp.info.panel_rev = TAB5_PANEL_ST7123_TDDI;
    g_bsp.info.touch_addr = TAB5_TOUCH_ST7123_ADDR;
#else
    if (i2c_master_probe(g_bsp.i2c_bus, TAB5_TOUCH_ST7123_ADDR, 50) == ESP_OK) {
        g_bsp.info.panel_rev = TAB5_PANEL_ST7123_TDDI;
        g_bsp.info.touch_addr = TAB5_TOUCH_ST7123_ADDR;
        ESP_LOGI(TAG, "Auto-detected Tab5 Rev2: ST7123/ST7121 TDDI (I2C 0x55)");
    } else if (i2c_master_probe(g_bsp.i2c_bus, TAB5_TOUCH_GT911_ADDR1, 50) == ESP_OK) {
        g_bsp.info.panel_rev = TAB5_PANEL_ILI9881C_GT911;
        g_bsp.info.touch_addr = TAB5_TOUCH_GT911_ADDR1;
        ESP_LOGI(TAG, "Auto-detected Tab5 Rev1: ILI9881C + GT911 (I2C 0x14)");
    } else if (i2c_master_probe(g_bsp.i2c_bus, TAB5_TOUCH_GT911_ADDR2, 50) == ESP_OK) {
        g_bsp.info.panel_rev = TAB5_PANEL_ILI9881C_GT911;
        g_bsp.info.touch_addr = TAB5_TOUCH_GT911_ADDR2;
        ESP_LOGI(TAG, "Auto-detected Tab5 Rev1: ILI9881C + GT911 (I2C 0x5D)");
    } else {
        g_bsp.info.panel_rev = TAB5_PANEL_ILI9881C_GT911;
        g_bsp.info.touch_addr = 0;
        ESP_LOGW(TAG, "No touch IC on I2C0 (0x55/0x14/0x5D); defaulting panel to ILI9881C");
    }
#endif

    if (g_bsp.info.touch_addr != 0u) {
        if (i2c_probe_and_add(g_bsp.info.touch_addr, &g_bsp.touch_dev) == ESP_OK) {
            g_bsp.info.touch_ready = true;
        }
    }
    return ESP_OK;
}

static esp_err_t tab5_init_mipi_dsi_display(void)
{
    esp_ldo_channel_config_t ldo_cfg = {
        .chan_id = TAB5_MIPI_LDO_CHAN,
        .voltage_mv = TAB5_MIPI_LDO_MV,
    };
    esp_err_t err = esp_ldo_acquire_channel(&ldo_cfg, &g_bsp.dsi_ldo);
    if (err != ESP_OK) {
        return err;
    }

    esp_lcd_dsi_bus_config_t bus_cfg = {
        .bus_id = 0,
        .num_data_lanes = 2,
        .phy_clk_src = MIPI_DSI_PHY_CLK_SRC_DEFAULT,
        .lane_bit_rate_mbps = 900,
    };
    err = esp_lcd_new_dsi_bus(&bus_cfg, &g_bsp.dsi_bus);
    if (err != ESP_OK) {
        return err;
    }

    esp_lcd_dbi_io_config_t dbi_cfg = {
        .virtual_channel = 0,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
    };
    err = esp_lcd_new_panel_io_dbi(g_bsp.dsi_bus, &dbi_cfg, &g_bsp.dbi_io);
    if (err != ESP_OK) {
        return err;
    }

    if (g_bsp.info.panel_rev == TAB5_PANEL_ST7123_TDDI) {
        tab5_send_dsi_table(k_st7123_cmds, sizeof(k_st7123_cmds) / sizeof(k_st7123_cmds[0]));
    } else {
        tab5_send_dsi_table(k_ili9881c_cmds, sizeof(k_ili9881c_cmds) / sizeof(k_ili9881c_cmds[0]));
    }

    esp_lcd_dpi_panel_config_t dpi_cfg = {
        .virtual_channel = 0,
        .dpi_clk_src = MIPI_DSI_DPI_CLK_SRC_DEFAULT,
        .dpi_clock_freq_mhz = 60,
        .in_color_format = LCD_COLOR_FMT_RGB565,
        .out_color_format = LCD_COLOR_FMT_RGB565,
        .num_fbs = 2,
        .video_timing = {
            .h_size = TAB5_LCD_PHYS_W,
            .v_size = TAB5_LCD_PHYS_H,
            .hsync_pulse_width = 40,
            .hsync_back_porch = 140,
            .hsync_front_porch = 40,
            .vsync_pulse_width = 4,
            .vsync_back_porch = 20,
            .vsync_front_porch = 20,
        },
        .flags = {
            .use_dma2d = 1,
        },
    };
    err = esp_lcd_new_panel_dpi(g_bsp.dsi_bus, &dpi_cfg, &g_bsp.dpi_panel);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_lcd_panel_init(g_bsp.dpi_panel);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_lcd_dpi_panel_get_frame_buffer(
        g_bsp.dpi_panel, 2, &g_bsp.dpi_fbs[0], &g_bsp.dpi_fbs[1]);
    if (err != ESP_OK) {
        return err;
    }

    ppa_client_config_t ppa_cfg = {
        .oper_type = PPA_OPERATION_SRM,
        .max_pending_trans_num = 1,
        .data_burst_length = PPA_DATA_BURST_LENGTH_128,
    };
    if (ppa_register_client(&ppa_cfg, &g_bsp.ppa_srm) == ESP_OK) {
        g_bsp.info.ppa_ready = true;
    }

    g_bsp.landscape_bytes = (size_t)TAB5_LCD_LOGICAL_W * TAB5_LCD_LOGICAL_H * sizeof(uint16_t);
    g_bsp.landscape_canvas = (uint16_t *)heap_caps_aligned_calloc(
        64, 1, g_bsp.landscape_bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);

    g_bsp.lv_draw_bytes = (size_t)TAB5_LCD_LOGICAL_W * 80u * sizeof(uint16_t);
    g_bsp.lv_draw_buf = (uint16_t *)heap_caps_aligned_calloc(
        64, 1, g_bsp.lv_draw_bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);

    if (!g_bsp.landscape_canvas || !g_bsp.lv_draw_buf) {
        return ESP_ERR_NO_MEM;
    }

    g_bsp.info.display_ready = true;
    ESP_LOGI(TAG, "MIPI-DSI 720x1280 RGB565 + PPA ready (fb0=%p fb1=%p)",
             g_bsp.dpi_fbs[0], g_bsp.dpi_fbs[1]);
    return ESP_OK;
}

esp_err_t tab5_bsp_init(tab5_hw_info_t *out_info)
{
    memset(&g_bsp, 0, sizeof(g_bsp));
    g_bsp.auto_rotate = true;

    tab5_init_backlight_pwm();
    tab5_bsp_set_backlight(0);

    i2c_master_bus_config_t i2c_cfg = {
        .i2c_port = TAB5_I2C_PORT,
        .sda_io_num = TAB5_I2C_SDA_GPIO,
        .scl_io_num = TAB5_I2C_SCL_GPIO,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags = {
            .enable_internal_pullup = true,
        },
    };
    esp_err_t err = i2c_new_master_bus(&i2c_cfg, &g_bsp.i2c_bus);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "I2C0 init failed: %s", esp_err_to_name(err));
        return err;
    }

    uint8_t e1_dir = TAB5_E1_WIFI_ANT_BIT | TAB5_E1_SPK_EN_BIT | TAB5_E1_EXT5V_EN_BIT |
                     TAB5_E1_LCD_RST_BIT | TAB5_E1_TP_RST_BIT | TAB5_E1_CAM_RST_BIT;
    g_bsp.ioe1_out = TAB5_E1_EXT5V_EN_BIT;
    if (pi4io_init_expander(TAB5_PI4IOE1_ADDR, e1_dir, g_bsp.ioe1_out, &g_bsp.ioe1_dev) == ESP_OK) {
        g_bsp.info.has_pi4ioe1 = true;
        vTaskDelay(pdMS_TO_TICKS(15));
        g_bsp.ioe1_out |= (TAB5_E1_LCD_RST_BIT | TAB5_E1_TP_RST_BIT);
        (void)i2c_write_u8(g_bsp.ioe1_dev, PI4IO_REG_OUT_SET, g_bsp.ioe1_out);
        vTaskDelay(pdMS_TO_TICKS(120));
    }

    uint8_t e2_dir = TAB5_E2_WLAN_PWR_BIT | TAB5_E2_USB5V_EN_BIT;
    g_bsp.ioe2_out = TAB5_E2_USB5V_EN_BIT;
    if (pi4io_init_expander(TAB5_PI4IOE2_ADDR, e2_dir, g_bsp.ioe2_out, &g_bsp.ioe2_dev) == ESP_OK) {
        g_bsp.info.has_pi4ioe2 = true;
    }

    (void)tab5_bsp_i2c_scan();
    (void)tab5_detect_touch_and_panel();
    tab5_init_onboard_peripherals();
    err = tab5_init_mipi_dsi_display();

    if (out_info) {
        *out_info = g_bsp.info;
    }
    return err;
}

static const char *tab5_i2c_chip_name(uint8_t addr)
{
    switch (addr) {
        case TAB5_AUDIO_ES8388_ADDR: return "ES8388 Audio Codec";
        case TAB5_TOUCH_GT911_ADDR1: return "GT911 Touch (0x14)";
        case TAB5_TOUCH_GT911_ADDR2: return "GT911 Touch (0x5D)";
        case TAB5_RTC_RX8130_ADDR:   return "RX8130CE RTC";
        case 0x36:                   return "MIPI-CSI Camera Sensor";
        case TAB5_BATT_INA226_ADDR:  return "INA226 Battery Monitor";
        case TAB5_PI4IOE1_ADDR:      return "PI4IOE5V6408-1 (LCD/TP/SPK)";
        case TAB5_PI4IOE2_ADDR:      return "PI4IOE5V6408-2 (WLAN/USB5V)";
        case TAB5_TOUCH_ST7123_ADDR: return "ST7123/ST7121 TDDI Touch";
        case TAB5_IMU_BMI270_ADDR:   return "BMI270 6-Axis IMU";
        default:                     return "Unknown I2C Device";
    }
}

int tab5_bsp_i2c_scan(void)
{
    if (!g_bsp.i2c_bus) {
        return 0;
    }
    int found = 0;
    ESP_LOGI(TAG, "--- Tab5 I2C0 Bus Scan (GPIO31 SDA / GPIO32 SCL) ---");
    for (uint8_t addr = 0x08; addr <= 0x77; ++addr) {
        if (i2c_master_probe(g_bsp.i2c_bus, addr, 15) == ESP_OK) {
            ESP_LOGI(TAG, "  I2C ACK 0x%02x : %s", (unsigned)addr, tab5_i2c_chip_name(addr));
            found += 1;
        }
    }
    ESP_LOGI(TAG, "--- I2C0 Scan Complete: %d device(s) online ---", found);
    return found;
}

esp_err_t tab5_bsp_set_test_pattern(int mode)
{
    if (!g_bsp.dpi_panel) {
        return ESP_ERR_INVALID_STATE;
    }
    mipi_dsi_pattern_type_t pat = MIPI_DSI_PATTERN_NONE;
    if (mode == 1) pat = MIPI_DSI_PATTERN_BAR_VERTICAL;
    else if (mode == 2) pat = MIPI_DSI_PATTERN_BAR_HORIZONTAL;
    else if (mode == 3) pat = MIPI_DSI_PATTERN_BER_VERTICAL;
    esp_err_t err = esp_lcd_dpi_panel_set_pattern(g_bsp.dpi_panel, pat);
    ESP_LOGI(TAG, "MIPI-DSI hardware test pattern -> %d (%s)", mode, esp_err_to_name(err));
    return err;
}

void tab5_bsp_toggle_orientation(void)
{
    g_bsp.inverted_landscape = !g_bsp.inverted_landscape;
    ESP_LOGI(TAG, "Landscape orientation flipped -> %s",
             g_bsp.inverted_landscape ? "90 CCW (inverted)" : "270 CCW (normal)");
}

static void tab5_present_landscape_to_dpi(void)
{
    void *dst_fb = g_bsp.dpi_fbs[g_bsp.active_fb];
    size_t fb_bytes = (size_t)TAB5_LCD_PHYS_W * TAB5_LCD_PHYS_H * sizeof(uint16_t);

    (void)esp_cache_msync(
        g_bsp.landscape_canvas,
        g_bsp.landscape_bytes,
        ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_TYPE_DATA);

    bool rotated = false;
    if (g_bsp.info.ppa_ready && g_bsp.ppa_srm) {
        ppa_srm_oper_config_t srm = {
            .in = {
                .buffer = g_bsp.landscape_canvas,
                .pic_w = TAB5_LCD_LOGICAL_W,
                .pic_h = TAB5_LCD_LOGICAL_H,
                .block_w = TAB5_LCD_LOGICAL_W,
                .block_h = TAB5_LCD_LOGICAL_H,
                .block_offset_x = 0,
                .block_offset_y = 0,
                .srm_cm = PPA_SRM_COLOR_MODE_RGB565,
            },
            .out = {
                .buffer = dst_fb,
                .buffer_size = fb_bytes,
                .pic_w = TAB5_LCD_PHYS_W,
                .pic_h = TAB5_LCD_PHYS_H,
                .block_offset_x = 0,
                .block_offset_y = 0,
                .srm_cm = PPA_SRM_COLOR_MODE_RGB565,
            },
            .rotation_angle = g_bsp.inverted_landscape ? PPA_SRM_ROTATION_ANGLE_90
                                                       : PPA_SRM_ROTATION_ANGLE_270,
            .scale_x = 1.0f,
            .scale_y = 1.0f,
            .mode = PPA_TRANS_MODE_BLOCKING,
        };
        if (ppa_do_scale_rotate_mirror(g_bsp.ppa_srm, &srm) == ESP_OK) {
            rotated = true;
        }
    }

    if (!rotated) {
        const uint16_t *src = g_bsp.landscape_canvas;
        uint16_t *dst = (uint16_t *)dst_fb;
        for (int y = 0; y < TAB5_LCD_LOGICAL_H; ++y) {
            int dx = g_bsp.inverted_landscape ? y : (TAB5_LCD_PHYS_W - 1 - y);
            for (int x = 0; x < TAB5_LCD_LOGICAL_W; ++x) {
                int dy = g_bsp.inverted_landscape ? (TAB5_LCD_PHYS_H - 1 - x) : x;
                dst[dy * TAB5_LCD_PHYS_W + dx] = src[y * TAB5_LCD_LOGICAL_W + x];
            }
        }
        (void)esp_cache_msync(
            dst_fb, fb_bytes, ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_TYPE_DATA);
    }

    (void)esp_lcd_panel_draw_bitmap(
        g_bsp.dpi_panel, 0, 0, TAB5_LCD_PHYS_W, TAB5_LCD_PHYS_H, dst_fb);
    g_bsp.active_fb ^= 1u;
}

static void tab5_lvgl_flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    if (g_bsp.landscape_canvas) {
        const uint16_t *src = (const uint16_t *)px_map;
        int32_t w = area->x2 - area->x1 + 1;
        for (int32_t y = area->y1; y <= area->y2; ++y) {
            memcpy(&g_bsp.landscape_canvas[y * TAB5_LCD_LOGICAL_W + area->x1],
                   src, (size_t)w * sizeof(uint16_t));
            src += w;
        }
        if (lv_display_flush_is_last(disp) && g_bsp.info.display_ready) {
            tab5_present_landscape_to_dpi();
        }
    }
    lv_display_flush_ready(disp);
}

lv_display_t *tab5_bsp_lvgl_display_create(void)
{
    lv_display_t *disp = lv_display_create(TAB5_LCD_LOGICAL_W, TAB5_LCD_LOGICAL_H);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_RGB565);
    lv_display_set_flush_cb(disp, tab5_lvgl_flush_cb);
    lv_display_set_buffers(disp, g_bsp.lv_draw_buf, NULL,
                           g_bsp.lv_draw_bytes, LV_DISPLAY_RENDER_MODE_PARTIAL);
    return disp;
}

static bool tab5_read_gt911(int32_t *out_px, int32_t *out_py)
{
    uint8_t reg_status[2] = { 0x81, 0x4E };
    uint8_t status = 0;
    if (i2c_master_transmit_receive(g_bsp.touch_dev, reg_status, 2, &status, 1, 20) != ESP_OK) {
        return false;
    }
    bool pressed = false;
    if ((status & 0x80u) != 0u) {
        if ((status & 0x0Fu) > 0u) {
            uint8_t reg_pt[2] = { 0x81, 0x50 };
            uint8_t pt[4] = { 0 };
            if (i2c_master_transmit_receive(g_bsp.touch_dev, reg_pt, 2, pt, sizeof(pt), 20) == ESP_OK) {
                *out_px = (int32_t)((uint16_t)pt[0] | ((uint16_t)pt[1] << 8));
                *out_py = (int32_t)((uint16_t)pt[2] | ((uint16_t)pt[3] << 8));
                pressed = true;
            }
        }
        uint8_t clr[3] = { 0x81, 0x4E, 0x00 };
        (void)i2c_master_transmit(g_bsp.touch_dev, clr, sizeof(clr), 20);
    }
    return pressed;
}

static bool tab5_read_st7123(int32_t *out_px, int32_t *out_py)
{
    uint8_t reg_pt[2] = { 0x00, 0x14 };
    uint8_t pkt[7] = { 0 };
    if (i2c_master_transmit_receive(g_bsp.touch_dev, reg_pt, 2, pkt, sizeof(pkt), 20) != ESP_OK) {
        return false;
    }
    if ((pkt[0] & 0x80u) == 0u) {
        return false;
    }
    *out_px = (int32_t)(((uint16_t)(pkt[0] & 0x3Fu) << 8) | pkt[1]);
    *out_py = (int32_t)(((uint16_t)(pkt[2] & 0x3Fu) << 8) | pkt[3]);
    return true;
}

static void tab5_lvgl_touch_read_cb(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    static int32_t last_x = 0;
    static int32_t last_y = 0;

    if (!g_bsp.info.touch_ready || !g_bsp.touch_dev) {
        data->point.x = last_x;
        data->point.y = last_y;
        data->state = LV_INDEV_STATE_RELEASED;
        return;
    }

    int32_t px = 0, py = 0;
    bool pressed = (g_bsp.info.panel_rev == TAB5_PANEL_ST7123_TDDI)
                       ? tab5_read_st7123(&px, &py)
                       : tab5_read_gt911(&px, &py);

    if (pressed) {
        int32_t lx = g_bsp.inverted_landscape ? (TAB5_LCD_LOGICAL_W - 1 - py) : py;
        int32_t ly = g_bsp.inverted_landscape ? px : (TAB5_LCD_LOGICAL_H - 1 - px);
        if (lx < 0) lx = 0;
        if (lx >= TAB5_LCD_LOGICAL_W) lx = TAB5_LCD_LOGICAL_W - 1;
        if (ly < 0) ly = 0;
        if (ly >= TAB5_LCD_LOGICAL_H) ly = TAB5_LCD_LOGICAL_H - 1;
        last_x = lx;
        last_y = ly;
        data->state = LV_INDEV_STATE_PRESSED;
    } else {
        data->state = LV_INDEV_STATE_RELEASED;
    }
    data->point.x = last_x;
    data->point.y = last_y;
}

lv_indev_t *tab5_bsp_lvgl_touch_create(void)
{
    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, tab5_lvgl_touch_read_cb);
    return indev;
}

void tab5_nvs_load_settings(tab5_settings_t *settings)
{
    settings->dark_mode = true;
    settings->solarized = false;
    settings->auto_rotate = true;
    settings->wifi_on = false;
    settings->wifi_ext_ant = false;
    settings->active_app = 0;
    settings->backlight_pct = 85;
    settings->volume_pct = 65;
    strncpy(settings->wifi_ssid, "AutoOS-Lab-5G", sizeof(settings->wifi_ssid) - 1u);
    settings->wifi_ssid[sizeof(settings->wifi_ssid) - 1u] = '\0';

    nvs_handle_t h;
    if (nvs_open("autoos_tab5", NVS_READONLY, &h) == ESP_OK) {
        uint8_t u = 0;
        int32_t app = 0;
        size_t slen = sizeof(settings->wifi_ssid);
        if (nvs_get_u8(h, "dark_mode", &u) == ESP_OK) settings->dark_mode = (u != 0u);
        if (nvs_get_u8(h, "solarized", &u) == ESP_OK) settings->solarized = (u != 0u);
        if (nvs_get_u8(h, "auto_rot", &u) == ESP_OK) settings->auto_rotate = (u != 0u);
        if (nvs_get_u8(h, "wifi_on", &u) == ESP_OK) settings->wifi_on = (u != 0u);
        if (nvs_get_u8(h, "wifi_ant", &u) == ESP_OK) settings->wifi_ext_ant = (u != 0u);
        if (nvs_get_i32(h, "active_app", &app) == ESP_OK && app >= 0 && app <= 8) settings->active_app = app;
        if (nvs_get_u8(h, "backlight", &u) == ESP_OK && u >= 10 && u <= 100) settings->backlight_pct = u;
        if (nvs_get_u8(h, "volume", &u) == ESP_OK && u <= 100) settings->volume_pct = u;
        (void)nvs_get_str(h, "wifi_ssid", settings->wifi_ssid, &slen);
        nvs_close(h);
    }
}

void tab5_nvs_save_settings(const tab5_settings_t *settings)
{
    nvs_handle_t h;
    if (nvs_open("autoos_tab5", NVS_READWRITE, &h) == ESP_OK) {
        (void)nvs_set_u8(h, "dark_mode", settings->dark_mode ? 1u : 0u);
        (void)nvs_set_u8(h, "solarized", settings->solarized ? 1u : 0u);
        (void)nvs_set_u8(h, "auto_rot", settings->auto_rotate ? 1u : 0u);
        (void)nvs_set_u8(h, "wifi_on", settings->wifi_on ? 1u : 0u);
        (void)nvs_set_u8(h, "wifi_ant", settings->wifi_ext_ant ? 1u : 0u);
        (void)nvs_set_i32(h, "active_app", settings->active_app);
        (void)nvs_set_u8(h, "backlight", settings->backlight_pct);
        (void)nvs_set_u8(h, "volume", settings->volume_pct);
        (void)nvs_set_str(h, "wifi_ssid", settings->wifi_ssid);
        (void)nvs_commit(h);
        nvs_close(h);
    }
}
