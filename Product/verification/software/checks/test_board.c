/* Exercise the actual board adapter with a register-level fixture. */
#include "board.c"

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
    CHECK(!previous_valid);
    puts("PASS cold start, P06, PWM, incremental refresh and error recovery");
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
    test_inputs();
    test_shutdown();
    return 0;
}
