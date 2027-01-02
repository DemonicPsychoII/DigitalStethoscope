cmake_minimum_required(VERSION 3.20.0)
get_filename_component(firmware "../../firmware" ABSOLUTE)
get_filename_component(upstream "../../../Development/system/coding/app" ABSOLUTE)
set(DTC_OVERLAY_FILE "${firmware}/boards/esp32s3_devkitc_procpu.overlay;${CMAKE_CURRENT_SOURCE_DIR}/app.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(b117_diagnostics)

target_include_directories(app PRIVATE
    ${firmware}/core ${firmware}/port ${firmware}/display
    ${upstream}/common ${upstream}/L2_application/L2_AUDIO
    ${upstream}/L1_services/L1_FILTER ${upstream}/L1_services/L1_BPM
)
target_sources(app PRIVATE main.c ${firmware}/port/board.c ${firmware}/core/encoder.c)
