/* Exercise the actual board adapter with a register-level fixture. */
#include "pilot_display.h"

static void count_render(const struct pilot_display *state, uint16_t *pixels);
static void count_waveform(const struct pilot_display *state, uint16_t *pixels);
#define B117_TIMING
#define pilot_render count_render
#define pilot_render_live_waveform count_waveform
#include "board.c"
#undef pilot_render
#undef pilot_render_live_waveform

static unsigned rendered, waveforms_rendered, timed, timed_bytes, wire_bytes;
static uint16_t panel_pixels[PANEL_PIXELS];
static uint16_t expected_logical[PANEL_PIXELS], expected_panel[PANEL_PIXELS];

static void count_render(const struct pilot_display *state, uint16_t *pixels)
{
    ++rendered;
    pilot_render(state, pixels);
}

static void count_waveform(const struct pilot_display *state, uint16_t *pixels)
{
    ++rendered;
    ++waveforms_rendered;
    pilot_render_live_waveform(state, pixels);
}

void timing_display_frame(uint32_t duration_ms, unsigned bytes)
{
    CHECK(duration_ms == 0);
    ++timed;
    timed_bytes = bytes;
}

static void receive_strip(unsigned x, unsigned y, const struct display_buffer_descriptor *descriptor,
                          const void *data)
{
    if (writes + 1U == fail_write) {
        return;
    }
    const uint8_t *bytes = data;
    for (unsigned row = 0; row < descriptor->height; ++row) {
        for (unsigned column = 0; column < descriptor->width; ++column) {
            panel_pixels[(y + row) * PANEL_WIDTH + x + column] = sys_get_be16(bytes);
            bytes += 2;
        }
    }
    wire_bytes += 11U + descriptor->buf_size;
}

static unsigned check_frame(const struct pilot_display *state, bool expect_render)
{
    unsigned rendered_before = rendered, writes_before = writes, timed_before = timed;
    wire_bytes = 0;
    pilot_render(state, expected_logical);
    pilot_rotate_panel(expected_logical, expected_panel, 40);
    CHECK(board_render(state) == 0);
    CHECK(rendered == rendered_before + expect_render && timed == timed_before + 1U);
    CHECK(timed_bytes == wire_bytes);
    CHECK(memcmp(panel_pixels, expected_panel, sizeof(panel_pixels)) == 0);
    return writes - writes_before;
}

void access_forget(void *bytes, unsigned size)
{
    memset(bytes, 0, size);
}

static void check_zero(const void *area, size_t count)
{
    const unsigned char *p = area;
    for (size_t byte = 0; byte < count; ++byte) {
        CHECK(p[byte] == 0);
    }
}

static void test_start(void)
{
    CHECK(board_start() == -ENODEV);
    CHECK(hold_power() == 0 && lines[3][46].high && lines[3][46].output);
    CHECK(board_start() == 0);
    CHECK(!lines[3][17].high && power == 0 && !lines[0][7].high);
    for (unsigned pin = 8; pin < 16; ++pin) {
        CHECK(lines[0][pin].output && !lines[0][pin].high);
    }
    reset_stuck = true;
    CHECK(board_panel_start() == -EIO && !started && writes == 0);
    reset_stuck = false;
    polls = 0;
    CHECK(board_panel_start() == 0 && started && polls == 2 && writes == 30 && frames == 1);
    CHECK(resets == 2 && release == 1);
    struct pilot_display splash = {.screen = SCREEN_STARTUP, .notice = "Starting"};
    CHECK(board_render(&splash) == 0 && writes == 30);
    splash.screen = SCREEN_LIVE;
    splash.volume = 10;
    fail_write = writes + 1U;
    CHECK(board_render(&splash) == -EIO && !previous_valid && writes == 31);
    CHECK(board_render(&splash) == 0 && previous_valid && writes == 61);
    CHECK(board_render(&splash) == 0 && writes == 61);
    started = false;
    polls = 0;
    CHECK(board_initializePanel() == 0 && !previous_valid);
    CHECK(board_render(&splash) == 0 && previous_valid && writes == 91);
    CHECK(board_set_brightness(100U) == 0 && power == 40000);
    CHECK(board_set_brightness(101U) == -EINVAL && power == 40000);
    CHECK(board_set_brightness(20U) == 0 && power == 8000);
    CHECK(board_set_light(true) == 0 && lines[3][17].high);
    board_clear_frames();
    check_zero(logical, sizeof(logical));
    check_zero(transformed, sizeof(transformed));
    check_zero(&window_plan, sizeof(window_plan));
    check_zero(strip, sizeof(strip));
    check_zero(&last_frame, sizeof(last_frame));
    CHECK(!previous_valid && !last_frame_valid);
    puts("PASS cold start, P06, PWM, incremental refresh and error recovery");
}

static void test_display_equivalence(void)
{
    on_display_write = receive_strip;
    struct pilot_display state = {.screen = SCREEN_LIVE, .battery = 85, .bpm_tenths = 720};
    CHECK(check_frame(&state, true) == 30U);
    state.milliseconds += 33U;
    state.elapsed += 33U;
    ++state.progress;
    CHECK(check_frame(&state, false) == 0);

    state.rotated = true;
    CHECK(check_frame(&state, true) > 0);
    CHECK(check_frame(&state, false) == 0);
    state.waveform[59] = 127;
    CHECK(check_frame(&state, true) > 0);
    state.battery = 40;
    CHECK(check_frame(&state, true) > 0);
    state.wifi = true;
    CHECK(check_frame(&state, true) > 0);
    state.charging = true;
    CHECK(check_frame(&state, true) > 0);
    state.connected = true;
    state.elapsed = 14999U;
    check_frame(&state, true);
    state.elapsed = 15000U;
    CHECK(check_frame(&state, true) > 0);
    ++state.elapsed;
    CHECK(check_frame(&state, false) == 0);

    state.screen = SCREEN_ACQUIRING;
    state.milliseconds = 466U;
    check_frame(&state, true);
    state.milliseconds = 499U;
    CHECK(check_frame(&state, false) == 0);
    state.milliseconds = 500U;
    CHECK(check_frame(&state, true) > 0);
    state.milliseconds = 999U;
    CHECK(check_frame(&state, false) == 0);
    state.milliseconds = 1000U;
    CHECK(check_frame(&state, true) > 0);

    state.screen = SCREEN_RECORD;
    state.elapsed = 66U;
    check_frame(&state, true);
    state.elapsed = 99U;
    CHECK(check_frame(&state, false) == 0);
    state.elapsed = 100U;
    CHECK(check_frame(&state, true) > 0);
    state.elapsed = 9999U;
    check_frame(&state, true);
    state.elapsed = 10000U;
    CHECK(check_frame(&state, true) > 0);
    state.elapsed = 10033U;
    CHECK(check_frame(&state, false) == 0);

    state.screen = SCREEN_HOLD;
    state.elapsed = 966U;
    state.notice = "Power off";
    check_frame(&state, true);
    state.elapsed = 999U;
    CHECK(check_frame(&state, false) == 0);
    state.elapsed = 1000U;
    CHECK(check_frame(&state, true) > 0);
    state.elapsed = 4999U;
    check_frame(&state, true);
    state.elapsed = 5000U;
    CHECK(check_frame(&state, true) > 0);
    state.elapsed = 5033U;
    CHECK(check_frame(&state, false) == 0);
    state.notice = "Wi-Fi setup";
    CHECK(check_frame(&state, true) > 0);

    state.screen = SCREEN_MENU;
    state.notice = NULL;
    check_frame(&state, true);
    state.waveform[59] = -127;
    CHECK(check_frame(&state, false) == 0);
    ++state.menu;
    CHECK(check_frame(&state, true) > 0);
    state.notice = "DEMO";
    CHECK(check_frame(&state, true) > 0);

    state.screen = SCREEN_CONNECTED;
    char notice[] = "Connecting";
    state.notice = notice;
    check_frame(&state, true);
    unsigned buffer_before = next_buffer;
    state.notice = "Connecting";
    CHECK(check_frame(&state, false) == 0 && next_buffer == buffer_before);
    state.notice = notice;
    notice[0] = 'R';
    CHECK(check_frame(&state, true) > 0);
    CHECK(check_frame(&state, false) == 0);
    state.notice = "A notice longer than the frame comparison can hold";
    CHECK(check_frame(&state, true) > 0 && !last_frame_valid);
    CHECK(check_frame(&state, true) == 0);

    state.screen = SCREEN_STARTUP;
    state.progress = 50;
    state.notice = NULL;
    check_frame(&state, true);
    state.notice = "";
    CHECK(check_frame(&state, true) > 0);

    state.screen = SCREEN_WIFI_SETUP;
    char key[] = "AAAAAAAAAAAA";
    state.notice = key;
    struct display_frame saved_frame;
    memcpy(&saved_frame, &last_frame, sizeof(saved_frame));
    CHECK(check_frame(&state, true) > 0 && !last_frame_valid);
    CHECK(check_frame(&state, true) == 0);
    key[0] = 'B';
    CHECK(check_frame(&state, true) > 0);
    CHECK(memcmp(&last_frame, &saved_frame, sizeof(last_frame)) == 0);

    state.screen = (enum pilot_screen)-1;
    check_frame(&state, true);
    CHECK(check_frame(&state, true) == 0 && !last_frame_valid);
    puts("PASS frame reuse, mutable notices, setup, rotated pixels and timer boundaries");
}

static void test_display_fields(void)
{
    /* Change one visible input at a time so another change cannot mask a stale frame. */
    struct pilot_display state = {.screen = SCREEN_LIVE, .bpm_tenths = 720};
    board_clear_frames();
    CHECK(check_frame(&state, true) > 0);
    state.bpm_tenths = 730;
    CHECK(check_frame(&state, true) > 0);
    state.confidence = 100;
    CHECK(check_frame(&state, true) > 0);
    state.filter = 1;
    CHECK(check_frame(&state, true) > 0);
    state.screen = SCREEN_REPLAY;
    CHECK(check_frame(&state, true) > 0);
    state.progress = 50;
    CHECK(check_frame(&state, true) > 0);
    state.screen = SCREEN_DEMO;
    CHECK(check_frame(&state, true) > 0);
    state.demo = 1;
    CHECK(check_frame(&state, true) > 0);
    state.screen = SCREEN_VOLUME;
    CHECK(check_frame(&state, true) > 0);
    state.volume = 50;
    CHECK(check_frame(&state, true) > 0);
    CHECK(check_frame(&state, false) == 0);
    puts("PASS individual display field changes and repeated volume frame");
}

static void test_display_invalidation(void)
{
    const struct pilot_display idle = {.screen = SCREEN_MENU, .battery = 85};
    const struct pilot_display change = {.screen = SCREEN_ACQUIRING, .wifi = true, .rotated = true};
    board_clear_frames();
    CHECK(check_frame(&idle, true) == 30U);
    unsigned windows = check_frame(&change, true);
    CHECK(windows >= 3U);
    const unsigned failed_windows[] = {1U, windows / 2U, windows};
    for (unsigned index = 0; index < ARRAY_SIZE(failed_windows); ++index) {
        check_frame(&idle, index != 1U);
        const unsigned timed_before = timed;
        fail_write = writes + failed_windows[index];
        CHECK(board_render(&change) == -EIO && writes == fail_write && !previous_valid);
        CHECK(timed == timed_before);
        fail_write = 0;
        const struct pilot_display *retry = index == 1U ? &change : &idle;
        CHECK(check_frame(retry, true) == 30U);
        CHECK(check_frame(retry, false) == 0);
    }
    board_clear_frames();
    check_zero(&last_frame, sizeof(last_frame));
    CHECK(check_frame(&idle, true) == 30U);

    started = false;
    polls = 0;
    CHECK(board_initializePanel() == 0);
    memset(panel_pixels, 0xff, sizeof(panel_pixels));
    CHECK(check_frame(&idle, true) == 30U);
    CHECK(check_frame(&idle, false) == 0);
    on_display_write = NULL;
    puts("PASS first, middle and last write failures, clear and panel reset force full resend");
}

static uint16_t reference_logical[2][PANEL_PIXELS];
static uint16_t reference_panel[PANEL_PIXELS], full_panel[PANEL_PIXELS];
static struct panel_plan reference_plan;
static uint8_t reference_strip[PANEL_TRANSFER_CAPACITY];
static unsigned reference_buffer, reference_band;
static bool reference_valid;

static bool next_reference_strip(struct panel_slice *slice)
{
    while (reference_band < PANEL_BANDS) {
        if (panel_encode_window(reference_panel, &reference_plan, reference_band, reference_strip, slice)) {
            return true;
        }
        ++reference_band;
    }
    return false;
}

static void check_display_write(unsigned x, unsigned y,
                                const struct display_buffer_descriptor *descriptor, const void *data)
{
    struct panel_slice slice;
    CHECK(next_reference_strip(&slice));
    CHECK(x == slice.x && y == slice.y && descriptor->width == slice.width);
    CHECK(descriptor->height == slice.height && descriptor->buf_size == slice.length);
    CHECK(memcmp(data, reference_strip, slice.length) == 0);
}

static void check_display_frame(const struct pilot_display *state, unsigned fail_after)
{
    uint16_t *current = reference_logical[reference_buffer];
    const uint16_t *previous = reference_valid ? reference_logical[1U - reference_buffer] : NULL;
    pilot_render(state, current);
    pilot_rotate_changed(current, previous, reference_panel, 40, &reference_plan);
    pilot_rotate_panel(current, full_panel, 40);
    CHECK(memcmp(reference_panel, full_panel, sizeof(full_panel)) == 0);

    reference_band = 0;
    unsigned before_writes = writes;
    unsigned before_buffer = next_buffer;
    unsigned before_render = rendered;
    fail_write = fail_after ? writes + fail_after : 0U;
    CHECK(board_render(state) == (fail_after ? -EIO : 0));
    if (fail_after) {
        CHECK(writes - before_writes == fail_after && next_buffer == before_buffer);
        CHECK(!previous_valid);
        reference_valid = false;
        return;
    }

    struct panel_slice unused;
    CHECK(!next_reference_strip(&unused));
    CHECK(previous_valid);
    if (rendered == before_render) {
        CHECK(writes == before_writes && next_buffer == before_buffer);
    } else {
        CHECK(rendered == before_render + 1U && next_buffer != before_buffer);
    }
    CHECK(memcmp(logical[1U - next_buffer], current, sizeof(reference_logical[0])) == 0);
    CHECK(memcmp(transformed, full_panel, sizeof(full_panel)) == 0);
    reference_valid = true;
    reference_buffer = 1U - reference_buffer;
}

static void test_live_waveform(void)
{
    struct pilot_display state = {.screen = SCREEN_LIVE, .battery = 85, .bpm_tenths = 720, .wifi = true};
    on_display_write = check_display_write;
    board_clear_frames();
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);
    state.waveform[0] = INT8_MIN;
    state.waveform[119] = INT8_MAX;
    check_display_frame(&state, 0);
    CHECK(live_buffers_ready);
    for (unsigned frame = 0; frame < 256; ++frame) {
        for (unsigned sample = 0; sample < sizeof(state.waveform); ++sample) {
            state.waveform[sample] = (int8_t)((int)((frame + sample * 127U) % 256U) + INT8_MIN);
        }
        state.milliseconds += 33U;
        state.elapsed += 33U;
        check_display_frame(&state, 0);
    }
    unsigned before_writes = writes;
    check_display_frame(&state, 0);
    CHECK(writes == before_writes);

    memset(state.waveform, 0, sizeof(state.waveform));
    check_display_frame(&state, 2);
    CHECK(live_buffers_ready && previous_live_layout.eligible);
    before_writes = writes;
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready && writes - before_writes == 30U);

    state.bpm_tenths = 725;
    check_display_frame(&state, 1);
    CHECK(previous_live_layout.bpm_tenths == 720U);
    check_display_frame(&state, 0);
    CHECK(previous_live_layout.bpm_tenths == 725U);

    state.wifi = false;
    check_display_frame(&state, 0);
    state.battery = 16;
    check_display_frame(&state, 0);
    state.charging = true;
    check_display_frame(&state, 0);
    state.filter = 2;
    check_display_frame(&state, 0);
    state.confidence = 75;
    check_display_frame(&state, 0);
    state.bpm_tenths = 9999;
    check_display_frame(&state, 0);
    state.connected = true;
    state.elapsed = 14999U;
    check_display_frame(&state, 0);
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);
    state.waveform[5] = INT8_MIN;
    check_display_frame(&state, 0);
    CHECK(live_buffers_ready);
    state.elapsed = 15000U;
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);
    state.bpm_tenths = 10000;
    check_display_frame(&state, 0);
    state.bpm_tenths = 0;
    check_display_frame(&state, 0);

    char notice[] = "Preparing clip";
    state.notice = notice;
    check_display_frame(&state, 0);
    CHECK(!previous_live_layout.eligible);
    notice[0] = '\0';
    check_display_frame(&state, 0);
    state.notice = "Tap to cancel";
    state.screen = SCREEN_SENDING;
    check_display_frame(&state, 0);
    state.notice = NULL;
    state.screen = SCREEN_LIVE;
    state.rotated = true;
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);
    const unsigned before_waveforms = waveforms_rendered;
    for (unsigned repeat = 0; repeat < 8; ++repeat) {
        check_display_frame(&state, 0);
        CHECK(!live_buffers_ready && waveforms_rendered == before_waveforms);
    }
    state.waveform[8] = INT8_MAX;
    check_display_frame(&state, 0);
    CHECK(live_buffers_ready && waveforms_rendered == before_waveforms);
    for (unsigned frame = 0; frame < 256; ++frame) {
        for (unsigned sample = 0; sample < sizeof(state.waveform); ++sample) {
            state.waveform[sample] = (int8_t)((int)((frame + sample * 127U) % 256U) + INT8_MIN);
        }
        check_display_frame(&state, 0);
    }
    CHECK(waveforms_rendered - before_waveforms == 256U);
    memset(state.waveform, 0, sizeof(state.waveform));
    check_display_frame(&state, 2);
    CHECK(waveforms_rendered - before_waveforms == 257U);
    before_writes = writes;
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready && writes - before_writes == 30U);
    state.waveform[119] = INT8_MIN;
    check_display_frame(&state, 0);
    CHECK(live_buffers_ready);
    state.battery = 40;
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);
    state.waveform[0] = INT8_MAX;
    check_display_frame(&state, 0);
    CHECK(live_buffers_ready);
    state.rotated = false;
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);

    state.screen = SCREEN_ACQUIRING;
    const unsigned blink_times[] = {499, 500, 999, 1000};
    for (unsigned index = 0; index < ARRAY_SIZE(blink_times); ++index) {
        state.milliseconds = blink_times[index];
        check_display_frame(&state, 0);
    }
    state.screen = SCREEN_HOLD;
    state.notice = "Wi-Fi setup";
    check_display_frame(&state, 0);
    state.screen = SCREEN_WIFI_SETUP;
    char setup_notice[] = "12345678";
    state.notice = setup_notice;
    check_display_frame(&state, 0);
    access_forget(setup_notice, sizeof(setup_notice));
    board_clear_frames();
    check_zero(logical, sizeof(logical));
    check_zero(transformed, sizeof(transformed));
    check_zero(strip, sizeof(strip));
    check_zero(&previous_live_layout, sizeof(previous_live_layout));
    CHECK(!previous_valid && !live_buffers_ready);

    reference_valid = false;
    state.screen = SCREEN_LIVE;
    state.notice = NULL;
    check_display_frame(&state, 0);
    check_display_frame(&state, 0);
    CHECK(!live_buffers_ready);
    state.waveform[5] = INT8_MAX;
    check_display_frame(&state, 0);
    CHECK(live_buffers_ready);
    polls = 0;
    CHECK(board_initializePanel() == 0);
    reference_valid = false;
    before_writes = writes;
    check_display_frame(&state, 0);
    CHECK(writes - before_writes == 30U);
    on_display_write = NULL;
    puts("PASS Live waveform pixels, panel windows and bytes across layout, failure and reset transitions");
}

static void read_sample(struct board_sample *state, uint32_t time)
{
    CHECK(board_sample_inputs(state, time) == 0);
    CHECK(!lock_held);
}

static void move_wheel(unsigned first, unsigned second, int sign, struct board_sample *state,
                       uint32_t time)
{
    static const unsigned phases[] = {1, 3, 2, 0};
    for (unsigned step = 0; step < 4U; ++step) {
        lines[3][first].high = !(phases[step] & 2U);
        lines[3][second].high = !(phases[step] & 1U);
        read_sample(state, time + step);
        CHECK(state->detents == (step == 3U ? sign : 0));
        CHECK(state->leftDetents == (first == 7 ? state->detents : 0));
        CHECK(state->rightDetents == (first == 1 ? state->detents : 0));
    }
}

static void test_inputs(void)
{
    struct board_sample state = {0};
    uint32_t now = UINT32_MAX - 100U;
    for (unsigned pin = 0; pin < 49U; ++pin) {
        if (!lines[3][pin].output) {
            lines[3][pin].high = true;
        }
    }
    lines[0][0].high = false;
    lines[0][1].high = true;
    lines[0][3].high = true;
    lines[0][4].high = true;
    lines[0][5].high = true;
    soc = 116;
    millivolts = 3800;
    read_sample(&state, now);
    CHECK(state.jack && !state.key && state.selected_filter == 2 && state.external_power);
    CHECK(!state.charging && !state.charge_fault && state.battery_percent == 100U && !state.battery_warning);
    CHECK(state.batteryMillivolts == 3800U && state.expanderInputs == 0x3aU);
    move_wheel(7, 39, 1, &state, now + 1U);
    move_wheel(1, 2, -1, &state, now + 5U);
    lines[3][3].high = false;
    lines[3][18].high = false;
    lines[0][1].high = false;
    read_sample(&state, now + 10U);
    CHECK(!state.jack && state.key && state.selected_filter == -1);
    lines[0][0].high = true;
    read_sample(&state, now + 20U);
    CHECK(state.selected_filter == 0);
    lines[3][18].high = true;
    lines[3][21].high = false;
    read_sample(&state, now + 30U);
    CHECK(state.selected_filter == 1);
    lines[3][21].high = true;
    read_sample(&state, now + 40U);
    CHECK(state.selected_filter == -1);
    for (unsigned pattern = 0; pattern < 8U; ++pattern) {
        bool usb_present = (pattern & 4U) != 0;
        bool fault = (pattern & 1U) == 0;
        bool active = (pattern & 2U) == 0;
        lines[0][3].high = !fault;
        lines[0][4].high = !active;
        lines[0][5].high = usb_present;
        read_sample(&state, now + 50U + 10U * pattern);
        CHECK(state.external_power == usb_present);
        CHECK(state.charge_fault == (usb_present && fault));
        CHECK(state.charging == (usb_present && !fault && active));
    }
    soc = 5;
    read_sample(&state, now + 999U);
    CHECK(state.battery_percent == 100U);
    read_sample(&state, now + 1000U);
    CHECK(state.battery_percent == 5U && state.battery_warning);
    soc = 6;
    millivolts = 3300;
    read_sample(&state, now + 2000U);
    CHECK(!state.battery_warning);
    millivolts = 3295;
    read_sample(&state, now + 3000U);
    CHECK(state.battery_warning);
    fail_expander = true;
    CHECK(board_sample_inputs(&state, now + 3010U) == -EIO && !lock_held);
    fail_expander = false;
    busy = true;
    CHECK(board_sample_inputs(&state, now + 3010U) == -EIO && !lock_held);
    busy = false;
    fail_gauge = true;
    read_sample(&state, now + 4000U);
    CHECK(state.battery_percent == 0U && state.battery_warning && state.batteryMillivolts == 0U);
    lines[0][5].high = false;
    CHECK(board_sample_inputs(&state, now + 5000U) == -ENXIO && !lock_held);
    busy = true;
    CHECK(board_sample_inputs(&state, now + 5000U) == -EBUSY && !lock_held);
    puts("PASS wheel polarity, all three switch throws, charger truth table, fuel gauge and failed reads");
}

static void test_shutdown(void)
{
    unsigned reads_before = polls;
    unsigned writes_before = writes;
    busy = fail_expander = true;
    board_power_down();
    CHECK(!lines[3][46].high && !lines[3][17].high && !power);
    CHECK(reads_before == polls && writes_before == writes);
    puts("PASS direct power release even when peripheral bus is busy");
}

int main(void)
{
    test_start();
    test_display_equivalence();
    test_display_fields();
    test_display_invalidation();
    test_live_waveform();
    test_inputs();
    test_shutdown();
    return 0;
}
