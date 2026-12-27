/* M5Stack Tab5 (ESP32-P4NRW32) Hardware BSP implementation for ESP-IDF v5.5.2. */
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
#define PI4IO_REG_IN_DEF_STA    0x09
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
    esp_ldo_channel_handle_t dsi_ldo;
    esp_lcd_dsi_bus_handle_t dsi_bus;
    esp_lcd_panel_io_handle_t dbi_io;
    esp_lcd_panel_handle_t dpi_panel;
    ppa_client_handle_t ppa_srm;

    void *dpi_fbs[2];
    uint8_t active_fb;
    uint16_t *landscape_canvas; /* 1280x720 RGB565 cache-aligned PSRAM shadow canvas */
    size_t landscape_bytes;
    uint16_t *lv_draw_buf;      /* 1280x80 RGB565 partial render strip */
    size_t lv_draw_bytes;

    tab5_hw_info_t info;
    uint8_t ioe1_out;
    uint8_t ioe2_out;
} g_bsp;

static esp_err_t pi4io_write_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t val)
{
    if (!dev) {
        return ESP_ERR_INVALID_STATE;
    }
    uint8_t buf[2] = { reg, val };
    return i2c_master_transmit(dev, buf, sizeof(buf), 100);
}

static esp_err_t pi4io_init_expander(uint8_t addr, uint8_t dir_mask, uint8_t init_out,
                                     i2c_master_dev_handle_t *out_dev)
{
    esp_err_t probe = i2c_master_probe(g_bsp.i2c_bus, addr, 50);
    if (probe != ESP_OK) {
        ESP_LOGW(TAG, "PI4IOE5V6408 @ 0x%02x not detected (%s)", addr, esp_err_to_name(probe));
        return probe;
    }

    i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = addr,
        .scl_speed_hz = TAB5_I2C_FREQ_HZ,
    };
    esp_err_t err = i2c_master_bus_add_device(g_bsp.i2c_bus, &dev_cfg, out_dev);
    if (err != ESP_OK) {
        return err;
    }

    /* Reset & configure outputs (1 = output, 0 = input; disable high-Z on outputs). */
    (void)pi4io_write_reg(*out_dev, PI4IO_REG_CHIP_RESET, 0xFF);
    vTaskDelay(pdMS_TO_TICKS(5));
    (void)pi4io_write_reg(*out_dev, PI4IO_REG_IO_DIR, dir_mask);
    (void)pi4io_write_reg(*out_dev, PI4IO_REG_OUT_H_IM, (uint8_t)(~dir_mask));
    (void)pi4io_write_reg(*out_dev, PI4IO_REG_PULL_EN, (uint8_t)(~dir_mask));
    (void)pi4io_write_reg(*out_dev, PI4IO_REG_PULL_SEL, 0x00);
    (void)pi4io_write_reg(*out_dev, PI4IO_REG_OUT_SET, init_out);
    ESP_LOGI(TAG, "PI4IOE5V6408 @ 0x%02x initialized (dir=0x%02x out=0x%02x)", addr, dir_mask, init_out);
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

/* Standard ILI9881C 2-lane MIPI-DSI RGB565 wakeup sequence (Tab5 Rev 1). */
static const uint8_t ili_page0[] = { 0x98, 0x81, 0x00 };
static const uint8_t ili_page1[] = { 0x98, 0x81, 0x01 };
static const uint8_t ili_2lane[] = { 0x01 }; /* 2-lane MIPI-DSI */
static const uint8_t ili_rgb565[] = { 0x55 };
static const uint8_t ili_madctl[] = { 0x00 };
static const uint8_t ili_teon[] = { 0x00 };

static const tab5_dsi_cmd_t k_ili9881c_cmds[] = {
    { 0xFF, ili_page1,  sizeof(ili_page1),  1 },
    { 0xB7, ili_2lane,  sizeof(ili_2lane),  1 },
    { 0xFF, ili_page0,  sizeof(ili_page0),  1 },
    { 0x3A, ili_rgb565, sizeof(ili_rgb565), 1 },
    { 0x36, ili_madctl, sizeof(ili_madctl), 1 },
    { 0x35, ili_teon,   sizeof(ili_teon),   1 },
    { 0x11, NULL,       0,                120 },
    { 0x29, NULL,       0,                 20 },
};

/* Standard ST7123 / ST7121 TDDI 2-lane MIPI-DSI RGB565 wakeup sequence (Tab5 Rev 2). */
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
        ESP_LOGW(TAG, "No touch IC responded on I2C0 (0x55/0x14/0x5D); defaulting panel to ILI9881C");
    }
#endif

    if (g_bsp.info.touch_addr != 0u) {
        i2c_device_config_t tcfg = {
            .dev_addr_length = I2C_ADDR_BIT_LEN_7,
            .device_address = g_bsp.info.touch_addr,
            .scl_speed_hz = TAB5_I2C_FREQ_HZ,
        };
        if (i2c_master_bus_add_device(g_bsp.i2c_bus, &tcfg, &g_bsp.touch_dev) == ESP_OK) {
            g_bsp.info.touch_ready = true;
        }
    }
    return ESP_OK;
}

static esp_err_t tab5_init_mipi_dsi_display(void)
{
    /* 1. Power MIPI-DSI PHY via ESP32-P4 internal LDO channel 3 (2500 mV). */
    esp_ldo_channel_config_t ldo_cfg = {
        .chan_id = TAB5_MIPI_LDO_CHAN,
        .voltage_mv = TAB5_MIPI_LDO_MV,
    };
    esp_err_t err = esp_ldo_acquire_channel(&ldo_cfg, &g_bsp.dsi_ldo);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "LDO ch%d acquire failed: %s", TAB5_MIPI_LDO_CHAN, esp_err_to_name(err));
        return err;
    }

    /* 2. Initialize 2-lane MIPI-DSI bus (900 Mbps/lane for 720x1280 @ ~60 Hz). */
    esp_lcd_dsi_bus_config_t bus_cfg = {
        .bus_id = 0,
        .num_data_lanes = 2,
        .phy_clk_src = MIPI_DSI_PHY_CLK_SRC_DEFAULT,
        .lane_bit_rate_mbps = 900,
    };
    err = esp_lcd_new_dsi_bus(&bus_cfg, &g_bsp.dsi_bus);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_lcd_new_dsi_bus failed: %s", esp_err_to_name(err));
        return err;
    }

    /* 3. Create DBI command IO and send panel-specific wakeup commands. */
    esp_lcd_dbi_io_config_t dbi_cfg = {
        .virtual_channel = 0,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
    };
    err = esp_lcd_new_panel_io_dbi(g_bsp.dsi_bus, &dbi_cfg, &g_bsp.dbi_io);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_lcd_new_panel_io_dbi failed: %s", esp_err_to_name(err));
        return err;
    }

    if (g_bsp.info.panel_rev == TAB5_PANEL_ST7123_TDDI) {
        tab5_send_dsi_table(k_st7123_cmds, sizeof(k_st7123_cmds) / sizeof(k_st7123_cmds[0]));
    } else {
        tab5_send_dsi_table(k_ili9881c_cmds, sizeof(k_ili9881c_cmds) / sizeof(k_ili9881c_cmds[0]));
    }

    /* 4. Create DPI video panel (720x1280 portrait, RGB565, 2 PSRAM FBs, DMA2D). */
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
        ESP_LOGE(TAG, "esp_lcd_new_panel_dpi failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_lcd_panel_init(g_bsp.dpi_panel);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_lcd_panel_init failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_lcd_dpi_panel_get_frame_buffer(
        g_bsp.dpi_panel, 2, &g_bsp.dpi_fbs[0], &g_bsp.dpi_fbs[1]);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "get_frame_buffer failed: %s", esp_err_to_name(err));
        return err;
    }

    /* 5. Register ESP32-P4 PPA SRM client for hardware 90-degree landscape->portrait rotation. */
    ppa_client_config_t ppa_cfg = {
        .oper_type = PPA_OPERATION_SRM,
        .max_pending_trans_num = 1,
        .data_burst_length = PPA_DATA_BURST_LENGTH_128,
    };
    if (ppa_register_client(&ppa_cfg, &g_bsp.ppa_srm) == ESP_OK) {
        g_bsp.info.ppa_ready = true;
    } else {
        ESP_LOGW(TAG, "PPA SRM registration failed; using CPU rotation fallback");
    }

    /* Allocate 64-byte cache-aligned 1280x720 PSRAM landscape canvas + 80-line LVGL strip. */
    g_bsp.landscape_bytes = (size_t)TAB5_LCD_LOGICAL_W * TAB5_LCD_LOGICAL_H * sizeof(uint16_t);
    g_bsp.landscape_canvas = (uint16_t *)heap_caps_aligned_calloc(
        64, 1, g_bsp.landscape_bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);

    g_bsp.lv_draw_bytes = (size_t)TAB5_LCD_LOGICAL_W * 80u * sizeof(uint16_t);
    g_bsp.lv_draw_buf = (uint16_t *)heap_caps_aligned_calloc(
        64, 1, g_bsp.lv_draw_bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);

    if (!g_bsp.landscape_canvas || !g_bsp.lv_draw_buf) {
        ESP_LOGE(TAG, "PSRAM canvas allocation failed");
        return ESP_ERR_NO_MEM;
    }

    g_bsp.info.display_ready = true;
    ESP_LOGI(TAG, "MIPI-DSI 720x1280 RGB565 + PPA ready (fb0=%p fb1=%p canvas=%p)",
             g_bsp.dpi_fbs[0], g_bsp.dpi_fbs[1], g_bsp.landscape_canvas);
    return ESP_OK;
}

esp_err_t tab5_bsp_init(tab5_hw_info_t *out_info)
{
    memset(&g_bsp, 0, sizeof(g_bsp));

    /* 1. Backlight off during reset/init. */
    tab5_init_backlight_pwm();
    tab5_bsp_set_backlight(0);

    /* 2. Initialize shared internal I2C0 master bus (GPIO 31 SDA, GPIO 32 SCL). */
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

    /* 3. Initialize PI4IOE5V6408 expanders (0x43, 0x44) and pulse LCD_RST / TP_RST. */
    uint8_t e1_dir = TAB5_E1_WIFI_ANT_BIT | TAB5_E1_SPK_EN_BIT | TAB5_E1_EXT5V_EN_BIT |
                     TAB5_E1_LCD_RST_BIT | TAB5_E1_TP_RST_BIT | TAB5_E1_CAM_RST_BIT;
    g_bsp.ioe1_out = TAB5_E1_EXT5V_EN_BIT; /* hold LCD_RST & TP_RST low briefly */
    if (pi4io_init_expander(TAB5_PI4IOE1_ADDR, e1_dir, g_bsp.ioe1_out, &g_bsp.ioe1_dev) == ESP_OK) {
        g_bsp.info.has_pi4ioe1 = true;
        vTaskDelay(pdMS_TO_TICKS(15));
        g_bsp.ioe1_out |= (TAB5_E1_LCD_RST_BIT | TAB5_E1_TP_RST_BIT);
        (void)pi4io_write_reg(g_bsp.ioe1_dev, PI4IO_REG_OUT_SET, g_bsp.ioe1_out);
        vTaskDelay(pdMS_TO_TICKS(120));
    }

    uint8_t e2_dir = TAB5_E2_WLAN_PWR_BIT | TAB5_E2_USB5V_EN_BIT;
    g_bsp.ioe2_out = TAB5_E2_USB5V_EN_BIT; /* keep C6 rail off until Phase 2 Wi-Fi enable */
    if (pi4io_init_expander(TAB5_PI4IOE2_ADDR, e2_dir, g_bsp.ioe2_out, &g_bsp.ioe2_dev) == ESP_OK) {
        g_bsp.info.has_pi4ioe2 = true;
    }

    /* 4. Auto-detect Tab5 Rev1 (ILI9881C + GT911) vs Rev2 (ST7123 TDDI). */
    (void)tab5_detect_touch_and_panel();

    /* 5. Bring up MIPI-DSI 720x1280 panel + PPA hardware rotator. */
    err = tab5_init_mipi_dsi_display();
    if (out_info) {
        *out_info = g_bsp.info;
    }
    return err;
}

static void tab5_present_landscape_to_dpi(void)
{
    void *dst_fb = g_bsp.dpi_fbs[g_bsp.active_fb];
    size_t fb_bytes = (size_t)TAB5_LCD_PHYS_W * TAB5_LCD_PHYS_H * sizeof(uint16_t);

    /* Writeback landscape canvas from CPU cache to PSRAM before PPA DMA reads it. */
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
            .rotation_angle = PPA_SRM_ROTATION_ANGLE_270,
            .scale_x = 1.0f,
            .scale_y = 1.0f,
            .mode = PPA_TRANS_MODE_BLOCKING,
        };
        if (ppa_do_scale_rotate_mirror(g_bsp.ppa_srm, &srm) == ESP_OK) {
            rotated = true;
        }
    }

    if (!rotated) {
        /* Fallback 90-degree CW (270 CCW) CPU rotation if PPA is unavailable. */
        const uint16_t *src = g_bsp.landscape_canvas;
        uint16_t *dst = (uint16_t *)dst_fb;
        for (int y = 0; y < TAB5_LCD_LOGICAL_H; ++y) {
            int dx = TAB5_LCD_PHYS_W - 1 - y;
            for (int x = 0; x < TAB5_LCD_LOGICAL_W; ++x) {
                dst[x * TAB5_LCD_PHYS_W + dx] = src[y * TAB5_LCD_LOGICAL_W + x];
            }
        }
        (void)esp_cache_msync(
            dst_fb, fb_bytes, ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_TYPE_DATA);
    }

    /* Notify DPI controller to scan out the updated framebuffer. */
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
        uint8_t points = status & 0x0Fu;
        if (points > 0u) {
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
        /* Map native portrait (720x1280) to rotated landscape (1280x720) matching PPA 270 CCW. */
        int32_t lx = py;
        int32_t ly = TAB5_LCD_LOGICAL_H - 1 - px;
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
    settings->active_app = 0;
    settings->backlight_pct = 85;

    nvs_handle_t h;
    if (nvs_open("autoos_tab5", NVS_READONLY, &h) == ESP_OK) {
        uint8_t dm = 1;
        int32_t app = 0;
        uint8_t bl = 85;
        if (nvs_get_u8(h, "dark_mode", &dm) == ESP_OK) {
            settings->dark_mode = (dm != 0u);
        }
        if (nvs_get_i32(h, "active_app", &app) == ESP_OK && app >= 0 && app <= 5) {
            settings->active_app = app;
        }
        if (nvs_get_u8(h, "backlight", &bl) == ESP_OK && bl >= 10 && bl <= 100) {
            settings->backlight_pct = bl;
        }
        nvs_close(h);
    }
}

void tab5_nvs_save_settings(const tab5_settings_t *settings)
{
    nvs_handle_t h;
    if (nvs_open("autoos_tab5", NVS_READWRITE, &h) == ESP_OK) {
        (void)nvs_set_u8(h, "dark_mode", settings->dark_mode ? 1u : 0u);
        (void)nvs_set_i32(h, "active_app", settings->active_app);
        (void)nvs_set_u8(h, "backlight", settings->backlight_pct);
        (void)nvs_commit(h);
        nvs_close(h);
    }
}
