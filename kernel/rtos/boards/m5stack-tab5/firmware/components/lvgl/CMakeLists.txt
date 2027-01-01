# Offline LVGL v9.2.2 ESP-IDF Component Wrapper (zero internet / component registry needed)
if(NOT DEFINED LVGL_ROOT)
    if(DEFINED ENV{LVGL_ROOT})
        set(LVGL_ROOT "$ENV{LVGL_ROOT}")
    else()
        set(LVGL_ROOT "/home/zpm/autostack/plan-artifacts/plan-126/third_party/lvgl-9.2.2")
    endif()
endif()

if(NOT EXISTS "${LVGL_ROOT}/lvgl.h")
    message(FATAL_ERROR "LVGL_ROOT (${LVGL_ROOT}) does not contain lvgl.h")
endif()

file(GLOB_RECURSE LVGL_SOURCES "${LVGL_ROOT}/src/*.c")

idf_component_register(
    SRCS ${LVGL_SOURCES}
    INCLUDE_DIRS "." "${LVGL_ROOT}"
)

target_compile_definitions(${COMPONENT_LIB} PUBLIC LV_CONF_INCLUDE_SIMPLE)
target_compile_options(${COMPONENT_LIB} PRIVATE -O2 -Wno-format -Wno-unused-function -Wno-unused-variable)
