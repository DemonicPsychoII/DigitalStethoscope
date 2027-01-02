#include "board.c"
#include "controls.h"

static struct pilot_device controller;
static struct pilot_controls controls;
static struct board_sample sample;
static int16_t recording[PILOT_CLIP_SAMPLES];
static const int16_t *const clips[PILOT_DEMO_COUNT] = {0};
static uint32_t milliseconds;

void access_forget(void *bytes, unsigned size)
{
    memset(bytes, 0, size);
}

static void drive(unsigned grounded)
{
    lines[3][18].high = !(grounded & 1U);
    lines[3][21].high = !(grounded & 2U);
    lines[0][0].high = !(grounded & 4U);
}

static void observe(unsigned grounded, int expected, unsigned interval)
{
    drive(grounded);
    milliseconds += interval;
    CHECK(board_sample_inputs(&sample, milliseconds) == 0);
    CHECK(sample.selected_filter == expected);
    pilot_apply_inputs(&controller, &controls, &sample, false, milliseconds);
}

static void select_path(unsigned path)
{
    unsigned previous = controller.display.filter;
    observe(1U << path, path, 10);
    observe(1U << path, path, 29);
    CHECK(controller.display.filter == previous);
    observe(1U << path, path, 1);
    CHECK(controller.display.filter == path && controller.mode == PILOT_LIVE);
}

int main(void)
{
    CHECK(hold_power() == 0 && board_start() == 0 && board_panel_start() == 0);
    for (unsigned pin = 0; pin < 49U; ++pin) {
        if (!lines[3][pin].output) {
            lines[3][pin].high = true;
        }
    }
    soc = 80;
    millivolts = 3800;
    pilot_init(&controller, recording, clips, milliseconds);
    const unsigned stops[] = {AUDIO_LISTENING_PATH_RAW, AUDIO_LISTENING_PATH_MURMUR,
                              AUDIO_LISTENING_PATH_BPM, AUDIO_LISTENING_PATH_MURMUR,
                              AUDIO_LISTENING_PATH_RAW};
    for (unsigned index = 0; index < ARRAY_SIZE(stops); ++index) {
        if (index) {
            observe(0, -1, 10);
            observe(BIT(stops[index - 1]) | BIT(stops[index]), -1, 10);
            CHECK(controller.display.filter == stops[index - 1]);
        }
        select_path(stops[index]);
        CHECK(controller.display.filter == (index <= 2 ? index : 4 - index));
    }
    puts("PASS Raw, Murmur, BPM and return with open and overlapping contacts and 29/30 ms debounce");
    observe(1, 0, 10);
    observe(2, 0, 9);
    observe(2, 1, 1);
    observe(0, -1, 10);
    observe(2, 1, 10);
    observe(4, 2, 20);
    CHECK(controller.display.filter == AUDIO_LISTENING_PATH_RAW);
    observe(4, 2, 30);
    CHECK(controller.display.filter == AUDIO_LISTENING_PATH_BPM);
    puts("PASS 9/10 ms input refresh, bounce and brief center crossing");

    const unsigned invalid[] = {0, 3, 5, 6, 7};
    for (unsigned index = 0; index < ARRAY_SIZE(invalid); ++index) {
        controls = (struct pilot_controls){0};
        pilot_init(&controller, recording, clips, milliseconds);
        select_path(AUDIO_LISTENING_PATH_MURMUR);
        observe(invalid[index], -1, 10);
        observe(invalid[index], -1, 999);
        CHECK(controller.mode == PILOT_LIVE && controller.display.filter == AUDIO_LISTENING_PATH_MURMUR);
        observe(invalid[index], -1, 1);
        CHECK(controller.mode == PILOT_FAULT && controller.display.volume == 0);
        struct pilot_display screen;
        pilot_screen_snapshot(&controller, &screen);
        CHECK(screen.notice && strcmp(screen.notice, "Check slider") == 0);
    }
    fail_expander = true;
    CHECK(board_sample_inputs(&sample, milliseconds + 10U) == -EIO && !lock_held);
    puts("PASS all five invalid states, last selection at 999 ms, muted slider fault at 1000 ms, expander error");
}
