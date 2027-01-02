/* Exercise the actual board adapter with a register-level fixture. */
#include "pilot_display.h"

static void count_render(const struct pilot_display *state, uint16_t *pixels);
#define B117_TIMING
#define pilot_render count_render
#include "board.c"
#undef pilot_render

static unsigned rendered, timed, timed_bytes, wire_bytes;
static uint16_t panel_pixels[PANEL_PIXELS];
static uint16_t reference_logical[PANEL_PIXELS], reference_panel[PANEL_PIXELS];

static void count_render(const struct pilot_display *state, uint16_t *pixels)
{
    ++rendered;
    pilot_render(state, pixels);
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
    pilot_render(state, reference_logical);
    pilot_rotate_panel(reference_logical, reference_panel, 40);
    CHECK(board_render(state) == 0);
    CHECK(rendered == rendered_before + expect_render && timed == timed_before + 1U);
    CHECK(timed_bytes == wire_bytes);
    CHECK(memcmp(panel_pixels, reference_panel, sizeof(panel_pixels)) == 0);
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
    CHECK(board_set_brightness(100U) == 0 && power == 40000);
    CHECK(board_set_brightness(101U) == -EINVAL && power == 40000);
    CHECK(board_set_brightness(20U) == 0 && power == 8000);
    CHECK(board_set_light(true) == 0 && lines[3][17].high);
    board_clear_frames();
    check_zero(logical, sizeof(logical));
    check_zero(transformed, sizeof(transformed));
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
    test_inputs();
    test_shutdown();
    return 0;
}
