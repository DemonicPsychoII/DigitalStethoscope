cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(b117_live)

get_filename_component(thesis "../../Development/system/coding/app" ABSOLUTE)
set(services ${thesis}/L1_services)
set(application ${thesis}/L2_application)

target_include_directories(app PRIVATE
    core port display stream
    ${thesis}/common ${application}/L2_AUDIO ${application}/L2_COMMUNICATION
    ${services}/L1_FILTER ${services}/L1_BPM ${services}/L1_FHIR
    ${services}/L1_WIFI ${services}/L1_STORAGE ${services}/L1_PORTAL
)

set(SOUND_PYTHON "${PYTHON_EXECUTABLE}" CACHE FILEPATH "Python interpreter with NumPy")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS sounds/generate_sounds.py)
execute_process(
    COMMAND "${SOUND_PYTHON}" "${CMAKE_CURRENT_SOURCE_DIR}/sounds/generate_sounds.py"
            --output "${CMAKE_CURRENT_BINARY_DIR}/sounds" --embedded-only
    COMMAND_ERROR_IS_FATAL ANY
)
set(loop_files "")
foreach(clip IN ITEMS heart murmur breathing)
    set(file_name "${CMAKE_CURRENT_BINARY_DIR}/sounds/${clip}.pcm")
    file(SIZE "${file_name}" length)
    if(NOT length EQUAL 320000)
        message(FATAL_ERROR "Unexpected 16 kHz PCM length for ${clip}")
    endif()
    list(APPEND loop_files "${file_name}")
endforeach()
configure_file(port/clips.S.in ${CMAKE_CURRENT_BINARY_DIR}/clips.S @ONLY)
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/clips.S PROPERTIES OBJECT_DEPENDS "${loop_files}")
set(pilot_board_sources ${CMAKE_CURRENT_BINARY_DIR}/pilot_sources)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    ${CMAKE_CURRENT_SOURCE_DIR}/port/prepare.py
    ${CMAKE_CURRENT_SOURCE_DIR}/upstream.sha256 ${services}/L1_WIFI/wifi.c ${services}/L1_PORTAL/portal.html
    ${application}/L2_COMMUNICATION/communication.c)
execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/port/prepare.py" "${pilot_board_sources}"
    RESULT_VARIABLE prepare_result
)
if(NOT prepare_result EQUAL 0)
    message(FATAL_ERROR "Could not prepare board-specific Wi-Fi access")
endif()
file(GLOB stream_sources CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/stream/*.c")
target_sources(app PRIVATE
    core/pilot.c core/encoder.c core/controls.c core/schedule.c core/panel.c core/monitor.c
    port/board.c port/runtime.c port/access.c
    display/pilot_display.c ${CMAKE_CURRENT_BINARY_DIR}/clips.S ${stream_sources}
    ${services}/L1_FILTER/filter.c ${services}/L1_FILTER/filter_coefficients.c
    ${services}/L1_BPM/bpm.c ${application}/L2_AUDIO/audio_bpm.c
    ${application}/L2_AUDIO/audio_processing.c
    ${pilot_board_sources}/wifi.c ${services}/L1_WIFI/wifi_dns.c
    ${services}/L1_WIFI/wifi_http.c ${services}/L1_WIFI/wifi_secure_connection.c
    ${services}/L1_STORAGE/storage.c ${services}/L1_PORTAL/portal.c
    ${services}/L1_FHIR/fhir.c ${pilot_board_sources}/communication.c
)
set_source_files_properties(${services}/L1_BPM/bpm.c PROPERTIES COMPILE_OPTIONS "-O2;-ffp-contract=fast")
set_source_files_properties(core/pilot.c core/panel.c display/pilot_display.c ${stream_sources} PROPERTIES COMPILE_OPTIONS "-O2")

generate_inc_file_for_target(app ${pilot_board_sources}/portal.html
    ${ZEPHYR_BINARY_DIR}/include/generated/portal.html.inc)
function(register_portal_linker_section)
    file(REAL_PATH "${ZEPHYR_BASE}" ZEPHYR_BASE)
    zephyr_linker_sources(SECTIONS ${services}/L1_PORTAL/portal-sections.ld)
endfunction()
register_portal_linker_section()

option(B117_TIMING "Print aggregate timing counters to the laboratory UART" OFF)
if(B117_TIMING)
    target_compile_definitions(app PRIVATE B117_TIMING=1)
    target_sources(app PRIVATE port/metrics.c)
endif()
