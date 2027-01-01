# AutoOS Tab5 Main Component:
# Links real M5Stack Tab5 BSP (MIPI-DSI + PPA + PI4IOE + GT911/ST7123 + LEDC + NVS)
# with freestanding AutoOS RTOS kernel (core/kernel.at via a2c),
# freestanding AutoUI 6-App Suite (core/tab5_suite.at via a2lvgl), and rtos_ui_bridge.

get_filename_component(AUTO_KERNEL_RTOS_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../.." ABSOLUTE)
get_filename_component(AUTO_KERNEL_ROOT_DIR "${AUTO_KERNEL_RTOS_DIR}/.." ABSOLUTE)

if(NOT DEFINED AUTO_GEN_DIR)
    if(DEFINED ENV{AUTO_GEN_DIR})
        set(AUTO_GEN_DIR "$ENV{AUTO_GEN_DIR}")
    else()
        set(AUTO_GEN_DIR "/home/zpm/autostack/plan-artifacts/plan-126/out/unified-r01")
    endif()
endif()

set(KERNEL_GEN_DIR "${AUTO_GEN_DIR}/kernel_gen")
set(UI_GEN_DIR "${AUTO_GEN_DIR}/ui_gen")

if(NOT EXISTS "${KERNEL_GEN_DIR}/generated.c")
    message(FATAL_ERROR "Missing ${KERNEL_GEN_DIR}/generated.c -- run prepare_tab5_fw.sh first")
endif()
if(NOT EXISTS "${UI_GEN_DIR}/app_gen.c")
    message(FATAL_ERROR "Missing ${UI_GEN_DIR}/app_gen.c -- run prepare_tab5_fw.sh first")
endif()

idf_component_register(
    SRCS
        "main.c"
        "tab5_bsp.c"
        "tab5_c6_wifi.c"
        "${AUTO_KERNEL_ROOT_DIR}/core/src/ak_ring.c"
        "${AUTO_KERNEL_ROOT_DIR}/core/src/ak_async.c"
        "${AUTO_KERNEL_RTOS_DIR}/port/common/observe_v2.c"
        "${AUTO_KERNEL_RTOS_DIR}/bridge/ak_xcore_rpc.c"
        "${AUTO_KERNEL_RTOS_DIR}/bridge/rtos_ui_bridge_v2.c"
        "${KERNEL_GEN_DIR}/generated.c"
        "${UI_GEN_DIR}/app_gen.c"
        "${UI_GEN_DIR}/lv_font_cjk_gen.c"
    INCLUDE_DIRS
        "."
        "${AUTO_KERNEL_ROOT_DIR}/core/include"
        "${AUTO_KERNEL_RTOS_DIR}/port/common"
        "${AUTO_KERNEL_RTOS_DIR}/port/common/generator"
        "${AUTO_KERNEL_RTOS_DIR}/bridge"
        "${KERNEL_GEN_DIR}"
        "${UI_GEN_DIR}"
    REQUIRES
        lvgl
        esp_lcd
        esp_driver_i2c
        esp_driver_gpio
        esp_driver_ledc
        esp_driver_ppa
        esp_driver_sdmmc
        sdmmc
        esp_hw_support
        esp_mm
        esp_timer
        nvs_flash
)

# Keep strict warnings on our C code while permitting a2c's unused-but-set locals in generated.c
set_source_files_properties(
    "${KERNEL_GEN_DIR}/generated.c"
    PROPERTIES COMPILE_OPTIONS "-Wno-unused-but-set-variable"
)
