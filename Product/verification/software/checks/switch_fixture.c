#include "board.c"
#include "contacts.h"

static struct pilot_device controller;
static struct pilot_controls controls;
static struct board_sample sample;
static int16_t recording[PILOT_CLIP_SAMPLES];
static const int16_t *const clips[PILOT_DEMO_COUNT] = {0};
static uint32_t milliseconds = UINT32_MAX - 45U;
static const struct contact_state *position;
static const struct contact_state *after_release;
static unsigned operations, fail_at, assertions, releases, recoveries;
static bool missing_sink, fail_setup, fail_after_assertion;

void access_forget(void *bytes, unsigned size)
{
    memset(bytes, 0, size);
}

static int access_selector(enum selector_operation operation)
{
    if (operation == CONFIGURE_PROBE) {
        ++recoveries;
        return fail_setup ? -EIO : 0;
    }
    CHECK(lock_held);
    ++operations;
    if (operation == ASSERT_PROBE) {
        ++assertions;
        CHECK(!lines[3][21].sinking && position->released == 0);
        if (fail_after_assertion) {
            lines[3][21].sinking = true;
            return -EIO;
        }
    }
    if (operation == RELEASE_PROBE) {
        ++releases;
        if (after_release) {
            position = after_release;
            after_release = NULL;
        }
    }
    if (operations == fail_at) {
        return -EIO;
    }
    if (operation == SAMPLE_RAW || operation == SAMPLE_MURMUR || operation == SAMPLE_PORT) {
        if (missing_sink) {
            lines[3][21].sinking = false;
        }
        unsigned low = lines[3][21].sinking ? position->driven : position->released;
        lines[3][18].high = !(low & BIT(0));
        lines[3][21].high = !(low & BIT(1));
        lines[0][0].high = !(low & BIT(2));
    }
    return 0;
}

static int read_position(const struct contact_state *state, unsigned interval)
{
    position = state;
    operations = assertions = releases = recoveries = settle_calls = 0;
    milliseconds += interval;
    int result = board_sample_inputs(&sample, milliseconds);
    CHECK(!lock_held && !lines[3][21].sinking);
    CHECK(assertions == releases);
    CHECK(lines[3][21].open_drain && !lines[3][18].output && !lines[0][0].output);
    return result;
}

static void check_combinations(void)
{
    for (unsigned orientation = 0; orientation < 2; ++orientation) {
        for (unsigned first = 0; first < 8; ++first) {
            for (unsigned second = 0; second < 8; ++second) {
                unsigned stops = first | second;
                const struct contact_state *state = &contacts[orientation][first][second];
                int expected = stops == 1 ? 0 : stops == 2 ? 1 : stops == 4 ? 2 : -1;
                unsigned before = polls;
                CHECK(read_position(state, 10) == 0);
                CHECK(sample.selected_filter == expected);
                CHECK(assertions == (state->released == 0));
                CHECK(polls - before == 1 + 2 * assertions);
                CHECK(settle_calls == 2 * assertions);
            }
        }
    }
    puts("PASS 128 combinations of both independent poles and orientations, including gaps and overlaps");
}

static void observe(unsigned orientation, unsigned stops, unsigned interval, int expected)
{
    CHECK(read_position(&contacts[orientation][stops][stops], interval) == 0);
    CHECK(sample.selected_filter == expected);
    pilot_apply_inputs(&controller, &controls, &sample, false, milliseconds);
}

static void reset_controller(void)
{
    controls = (struct pilot_controls){0};
    pilot_init(&controller, recording, clips, milliseconds);
}

static void check_travel(void)
{
    for (unsigned orientation = 0; orientation < 2; ++orientation) {
        reset_controller();
        const int paths[] = {0, 1, 2, 1, 0};
        for (unsigned index = 0; index < ARRAY_SIZE(paths); ++index) {
            unsigned previous = controller.display.filter;
            int path = paths[index];
            if (index) {
                observe(orientation, 0, 10, -1);
                observe(orientation, BIT(path) | BIT(previous), 10, -1);
            }
            observe(orientation, BIT(path), 10, path);
            observe(orientation, BIT(path), 29, path);
            CHECK(controller.display.filter == previous);
            observe(orientation, BIT(path), 1, path);
            CHECK(controller.display.filter == (unsigned)path && controller.mode == PILOT_LIVE);
        }
        observe(orientation, 1, 10, 0);
        observe(orientation, 4, 9, 0);
        CHECK(operations == 0);
        observe(orientation, 4, 1, 2);
        observe(orientation, 2, 10, 1);
        observe(orientation, 4, 10, 2);
        CHECK(controller.display.filter == 0U);
        observe(orientation, 4, 30, 2);
        CHECK(controller.display.filter == 2U);

        const unsigned invalid[] = {0, 3, 5, 6, 7};
        for (unsigned index = 0; index < ARRAY_SIZE(invalid); ++index) {
            reset_controller();
            observe(orientation, 2, 10, 1);
            observe(orientation, 2, 30, 1);
            observe(orientation, invalid[index], 10, -1);
            observe(orientation, invalid[index], 999, -1);
            CHECK(controller.mode == PILOT_LIVE && controller.display.filter == 1U);
            observe(orientation, invalid[index], 1, -1);
            CHECK(controller.mode == PILOT_FAULT && controller.display.volume == 0);
            struct pilot_display screen;
            pilot_screen_snapshot(&controller, &screen);
            CHECK(screen.notice && strcmp(screen.notice, "Check slider") == 0);
        }
    }
    puts("PASS both sweeps, 9/10 ms refresh, 29/30 ms debounce, brief centre, 999/1000 ms fault and mute");
}

static void check_interrupted_reads(void)
{
    const struct contact_state *left = &contacts[1][1][1];
    const struct contact_state *right = &contacts[1][4][4];
    CHECK(read_position(left, 10) == 0 && operations == 11);
    for (unsigned index = 1; index <= 11; ++index) {
        fail_at = index;
        CHECK(read_position(left, 10) == -EIO);
        CHECK(recoveries == (index == 8));
        fail_at = 0;
        CHECK(read_position(right, 10) == 0 && sample.selected_filter == 2);
    }
    fail_after_assertion = true;
    CHECK(read_position(right, 10) == -EIO && releases == 1);
    fail_after_assertion = false;
    missing_sink = true;
    CHECK(read_position(right, 10) == -EIO && releases == 1);
    missing_sink = false;
    busy = true;
    CHECK(read_position(left, 10) == -EIO && operations == 0);
    busy = false;
    for (unsigned changed = 1; changed < 8; ++changed) {
        after_release = &contacts[0][changed][changed];
        CHECK(read_position(right, 10) == 0 && sample.selected_filter == -1);
        CHECK(!after_release);
    }
    puts("PASS all 11 I/O failure points, partial assertion, lost sink, busy bus, seven release mismatches");
}

static void check_other_signals(void)
{
    for (unsigned bits = 0; bits < 16; ++bits) {
        bool power_present = bits & 1;
        bool fault = bits & 2;
        bool active = bits & 4;
        bool plugged = bits & 8;
        lines[0][5].high = power_present;
        lines[0][3].high = !fault;
        lines[0][4].high = !active;
        lines[0][1].high = plugged;
        CHECK(read_position(&contacts[1][4][4], 10) == 0 && sample.selected_filter == 2);
        CHECK(sample.external_power == power_present && sample.jack == plugged);
        CHECK(sample.charge_fault == (power_present && fault));
        CHECK(sample.charging == (power_present && !fault && active));
    }
    puts("PASS jack, external power and charging status across 16 combinations while probing");
}

int main(void)
{
    selector_callback = access_selector;
    fail_setup = true;
    CHECK(hold_power() == 0 && board_start() == -EIO);
    fail_setup = false;
    CHECK(board_start() == 0 && !lines[3][21].sinking);
    selector_callback = NULL;
    CHECK(board_panel_start() == 0);
    for (unsigned pin = 0; pin < 49U; ++pin) {
        if (!lines[3][pin].output) {
            lines[3][pin].high = true;
        }
    }
    soc = 80;
    millivolts = 3800;
    selector_callback = access_selector;
    check_combinations();
    check_travel();
    check_interrupted_reads();
    check_other_signals();
    return 0;
}
