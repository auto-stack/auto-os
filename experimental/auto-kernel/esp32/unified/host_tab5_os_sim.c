/* Automated 1280x720 verification harness for Modular Chinese AutoOS Tab5 OS Shell:
 *  - core/kernel.at (AutoOS RTOS multi-task scheduler & IPC)
 *  - core/tab5_os/tab5_os.at (8 modular apps + Control Center + Lock Screen)
 *  - Noto Sans CJK SC 4-bpp subset font (lv_font_cjk_{14,16,24,32})
 *  - Auto-popup touch virtual keyboard (LV_USE_KEYBOARD)
 *  - Smooth lv_anim_t view reveal transitions
 *  - Simulated BMI270 / RX8130CE / INA226 / ES8388 Task 1 sensor updates */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "rtos_ui_bridge.h"

#define W 1280
#define H 720

static uint16_t fb[W * H];
static uint16_t draw_buf[W * 40];

static int32_t ptr_x = 0;
static int32_t ptr_y = 0;
static bool ptr_pressed = false;
static uint32_t sensor_polls = 0;

static void check_fail(int line, const char *msg)
{
    fprintf(stderr, "TAB5-OS-SIM FAIL line=%d %s\n", line, msg);
    exit(1);
}
#define CHECK(cond, msg) do { if (!(cond)) check_fail(__LINE__, msg); } while (0)

static void disp_flush(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    const uint16_t *src = (const uint16_t *)px_map;
    for (int32_t y = area->y1; y <= area->y2; ++y) {
        int32_t w = area->x2 - area->x1 + 1;
        memcpy(&fb[y * W + area->x1], src, (size_t)w * sizeof(uint16_t));
        src += w;
    }
    lv_display_flush_ready(disp);
}

static void touch_read(lv_indev_t *indev, lv_indev_data_t *data)
{
    (void)indev;
    data->point.x = ptr_x;
    data->point.y = ptr_y;
    data->state = ptr_pressed ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

static void save_ppm(const char *dir, const char *name)
{
    char path[640];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "wb");
    CHECK(f != NULL, "open ppm");
    fprintf(f, "P6\n%d %d\n255\n", W, H);
    static uint8_t row[W * 3];
    for (int y = 0; y < H; ++y) {
        for (int x = 0; x < W; ++x) {
            uint16_t p = fb[y * W + x];
            row[x * 3 + 0] = (uint8_t)(((p >> 11) & 0x1fu) * 255u / 31u);
            row[x * 3 + 1] = (uint8_t)(((p >> 5) & 0x3fu) * 255u / 63u);
            row[x * 3 + 2] = (uint8_t)((p & 0x1fu) * 255u / 31u);
        }
        fwrite(row, 1, sizeof row, f);
    }
    fclose(f);
}

static uint32_t fb_checksum(void)
{
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < (size_t)W * H; ++i) {
        h ^= fb[i];
        h *= 16777619u;
    }
    return h;
}

/* Simulate Task 1 polling BMI270 + INA226 + RX8130CE */
static void sim_bg_task1(AutoOsRtosUi *rtos, void *ctx)
{
    (void)ctx;
    sensor_polls += 1u;
    if ((sensor_polls % 5u) == 0u) {
        rtos->model.imu_pitch = 4;
        rtos->model.imu_roll = -2;
        rtos->model.batt_pct = 91;
        rtos->model.batt_mv = 8140;
        (void)app_apply_dirty(&rtos->ui, &rtos->model,
                              APP_DIRTY_IMU_PITCH | APP_DIRTY_IMU_ROLL |
                              APP_DIRTY_BATT_PCT | APP_DIRTY_BATT_MV);
    }
}

static void settle_anim(AutoOsRtosUi *rtos)
{
    /* Let 180ms lv_anim_t reveal finish completely before capturing frame. */
    for (int i = 0; i < 12; ++i) {
        autoos_rtos_ui_step(rtos, 20);
    }
}

static void tap_obj(AutoOsRtosUi *rtos, lv_obj_t *obj)
{
    lv_area_t a;
    lv_obj_get_coords(obj, &a);
    ptr_x = (a.x1 + a.x2) / 2;
    ptr_y = (a.y1 + a.y2) / 2;
    ptr_pressed = true;
    autoos_rtos_ui_step(rtos, 20);
    ptr_pressed = false;
    settle_anim(rtos);
}

static void post_settle(AutoOsRtosUi *rtos, int32_t evt, int32_t arg)
{
    CHECK(autoos_rtos_ui_post(rtos, evt, arg) == 0, "ipc post ok");
    settle_anim(rtos);
}

int main(int argc, char **argv)
{
    CHECK(argc == 2, "usage: host_tab5_os_sim <out_dir>");
    const char *out_dir = argv[1];

    lv_init();
    lv_display_t *disp = lv_display_create(W, H);
    lv_display_set_flush_cb(disp, disp_flush);
    lv_display_set_buffers(disp, draw_buf, NULL, sizeof draw_buf, LV_DISPLAY_RENDER_MODE_PARTIAL);

    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(indev, touch_read);

    static AutoOsRtosUi rtos;
    CHECK(autoos_rtos_ui_init(&rtos, 16, 100, sim_bg_task1, NULL) == 0, "init ok");
    settle_anim(&rtos);

    /* 1. Chinese 4x2 Launcher Home */
    save_ppm(out_dir, "os_01_launcher_cn.ppm");
    uint32_t h1 = fb_checksum();

    /* 2. Tap Control Center button -> animated expand + adjust brightness & volume */
    tap_obj(&rtos, rtos.ui.btn_ctrl);
    CHECK(rtos.model.ctrl_open == true, "control center opened via real touch");
    post_settle(&rtos, APP_EVT_SET_BRIGHTNESS, 62);
    post_settle(&rtos, APP_EVT_SET_VOLUME, 80);
    CHECK(rtos.model.brightness == 62 && rtos.model.volume == 80, "brightness/volume updated");
    save_ppm(out_dir, "os_02_ctrl_center.ppm");
    uint32_t h2 = fb_checksum();
    CHECK(h2 != h1, "control center differs from home");

    /* 3. Open Notes (App 6) and TAP textarea to trigger auto-popup virtual keyboard! */
    post_settle(&rtos, APP_EVT_OPEN_APP, 6);
    CHECK(rtos.model.active_app == 6, "notes app active");
#if LV_USE_KEYBOARD
    CHECK(rtos.ui.vkbd != NULL && lv_obj_has_flag(rtos.ui.vkbd, LV_OBJ_FLAG_HIDDEN),
          "vkbd hidden before textarea focus");
    tap_obj(&rtos, rtos.ui.ta_note);
    CHECK(!lv_obj_has_flag(rtos.ui.vkbd, LV_OBJ_FLAG_HIDDEN),
          "vkbd popped up automatically on textarea touch focus!");
#endif
    save_ppm(out_dir, "os_03_notes_vkbd.ppm");
    uint32_t h3 = fb_checksum();
    CHECK(h3 != h2, "notes+vkbd frame differs");

#if LV_USE_KEYBOARD
    /* Dismiss keyboard cleanly before switching to Settings */
    lv_obj_add_flag(rtos.ui.vkbd, LV_OBJ_FLAG_HIDDEN);
    settle_anim(&rtos);
#endif

    /* 4. Open Settings (App 7), switch to Solarized theme, save NVS */
    post_settle(&rtos, APP_EVT_OPEN_APP, 7);
    post_settle(&rtos, APP_EVT_CYCLE_PALETTE, 0);
    post_settle(&rtos, APP_EVT_SAVE_NVS, 0);
    CHECK(rtos.model.nvs_saves == 1, "nvs save count incremented");
    save_ppm(out_dir, "os_04_settings_solarized.ppm");
    uint32_t h4 = fb_checksum();
    CHECK(h4 != h3, "settings solarized frame differs");

    /* Restore Auto Dark theme & open Hardware Info (App 8) */
    post_settle(&rtos, APP_EVT_CYCLE_PALETTE, 0);
    post_settle(&rtos, APP_EVT_OPEN_APP, 8);
    CHECK(rtos.model.batt_mv == 8140 && rtos.model.imu_pitch == 4,
          "Task 1 sensor polling updated INA226 & BMI270 model fields");
    save_ppm(out_dir, "os_05_hwinfo.ppm");
    uint32_t h5 = fb_checksum();
    CHECK(h5 != h4, "hwinfo frame differs");

    /* 6. Enter Lock/Sleep screen & verify Wake */
    post_settle(&rtos, APP_EVT_SLEEP_SCREEN, 0);
    CHECK(rtos.model.locked == true, "lock screen active");
    save_ppm(out_dir, "os_06_lockscreen.ppm");
    uint32_t h6 = fb_checksum();
    CHECK(h6 != h5, "lock screen differs");

    tap_obj(&rtos, rtos.ui.btn_wake);
    CHECK(rtos.model.locked == false, "wake button unlocked screen via real touch");

    CHECK(rtos.stats.kernel_traps == 0 && port_fault == 0 && autoos_foreign_fault == 0,
          "zero kernel/port faults");

    lv_mem_monitor_t mon;
    lv_mem_monitor(&mon);
    printf("TAB5_OS_CN_PASS frames=%08x,%08x,%08x,%08x,%08x,%08x "
           "t2_wakes=%d t1_wakes=%d ipc=%u sensors=%u lv_mem=%zu/%zu frag=%u%%\n",
           h1, h2, h3, h4, h5, h6,
           (int)autoos_rtos_ui_task_wakes(&rtos, AUTOOS_TASK_UI),
           (int)autoos_rtos_ui_task_wakes(&rtos, AUTOOS_TASK_BG),
           (unsigned)rtos.stats.ipc_delivered, (unsigned)sensor_polls,
           mon.total_size - mon.free_size, mon.total_size, (unsigned)mon.frag_pct);

    autoos_rtos_ui_deinit(&rtos);
    lv_deinit();
    return 0;
}
