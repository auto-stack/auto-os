cmake_minimum_required(VERSION 3.16)

# Offline local component directory (contains lvgl wrapper pointing to LVGL_ROOT)
set(EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/components")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(autoos_tab5)
