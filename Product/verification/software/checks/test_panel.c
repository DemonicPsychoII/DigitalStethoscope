#include "panel.h"
#include "access.h"
#include "pilot_display.c"
#include <stdlib.h>
#include <stdio.h>
#undef assert
#define assert(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
        exit(1); \
    } \
} while (0)
#include <string.h>

static uint16_t logical[PANEL_PIXELS];
static uint16_t expected[PANEL_PIXELS];
static uint16_t last[PANEL_PIXELS];
static uint16_t physical[PANEL_PIXELS];
static uint16_t running[PANEL_PIXELS];
static uint8_t bytes[PANEL_TRANSFER_CAPACITY + 2U];
static struct panel_plan plan;

struct frame_result {
    unsigned writes;
    unsigned wire_bytes;
};

static struct frame_result validate(struct pilot_display *state, bool refresh)
{
    struct frame_result result = {0};
    pilot_render(state, logical);
    pilot_rotate_panel(logical, expected, 40);
    pilot_rotate_changed(logical, refresh ? NULL : last, running, 40, &plan);
    assert(memcmp(running, expected, sizeof(expected)) == 0);
    bytes[0] = 0xAA;
    bytes[sizeof(bytes)-1] = 0x55;
    for (unsigned band = 0; band < PANEL_BANDS; ++band) {
        struct panel_slice slice;
        while (panel_encode_window(running, &plan, band, &bytes[1], &slice)) {
            assert(slice.x + slice.width <= PANEL_WIDTH && slice.width != 0);
            assert(slice.y >= band * PANEL_STRIP_HEIGHT && slice.y + slice.height <= PANEL_WIDTH && slice.height);
            assert(slice.length == 2U * (unsigned)slice.width * slice.height);
            assert(slice.length <= PANEL_TRANSFER_CAPACITY);
            assert(bytes[0] == 0xAA && bytes[sizeof(bytes)-1] == 0x55);
            unsigned cursor = 1U;
            for (unsigned y = slice.y; y < (unsigned)slice.y + slice.height; ++y) {
                for (unsigned x = slice.x; x < (unsigned)slice.x + slice.width; ++x) {
                    physical[y * PANEL_WIDTH + x] = (uint16_t)((bytes[cursor] << 8U) | bytes[cursor+1U]);
                    cursor += 2U;
                }
            }
            ++result.writes;
            /* Column and row window commands each take 5 bytes. Memory write takes one. */
            result.wire_bytes += 11U + slice.length;
        }
    }
    assert(memcmp(physical, expected, sizeof(expected)) == 0);
    memcpy(last, logical, sizeof(last));
    return result;
}

static void test_text(void)
{
    const char *alphabet = "ABCDEFGHJKLNPQRSTUVXYZ0123456789";
    struct display_line row = {0};
    int widest = 0;
    for (unsigned glyph = 0; alphabet[glyph]; ++glyph) {
        char label[ACCESS_KEY_LENGTH + 1U];
        memset(label, alphabet[glyph], ACCESS_KEY_LENGTH);
        label[ACCESS_KEY_LENGTH] = 0;
        display_fitLine(&row, label, DISPLAY_FONT_DETAIL, 178);
        assert(!row.truncated && row.length == ACCESS_KEY_LENGTH);
        if (row.width > widest) {
            widest = row.width;
        }
    }
    printf("SETUP %u symbols at most %d/16 px of 178 px\n", ACCESS_KEY_LENGTH, widest);
    const char *labels[] = {"Wi-Fi fault", "Set up Wi-Fi", "No profile", "Registering",
                            "Connecting", "Verifying", "Storage fault", "Starting"};
    for (unsigned index = 0; index < sizeof(labels) / sizeof(labels[0]); ++index) {
        display_fitLine(&row, labels[index], DISPLAY_FONT_LABEL, 140);
        assert(!row.truncated);
    }
}

static void test_all_frames(void)
{
    struct pilot_display state = {.screen = SCREEN_STARTUP, .notice = "Starting"};
    struct frame_result result = validate(&state, true);
    assert(result.wire_bytes == 115530 && result.writes == 30);
    assert(!validate(&state, false).writes);
    for (unsigned progress = 0; progress <= 100; ++progress) {
        state.progress = progress;
        validate(&state, false);
    }
    for (unsigned mode = 0; mode <= SCREEN_STARTUP; ++mode) {
        state = (struct pilot_display){.screen = (enum pilot_screen)mode};
        for (unsigned frame = 0; frame < 24; ++frame) {
            state.wifi = (frame & 1U) != 0;
            state.connected = (frame & 2U) != 0;
            state.battery = frame * 4U;
            state.rotated = (frame & 4U) != 0;
            state.progress = 21U * frame % 101U;
            state.milliseconds = frame * 83U;
            state.volume = state.progress;
            state.menu = frame % 5U;
            state.filter = frame % 3U;
            state.demo = state.filter;
            state.confidence = frame % 2U ? 0U : 100U;
            state.bpm_tenths = frame % 2U ? 0U : 798U;
            if (mode == SCREEN_WIFI_SETUP) {
                state.notice = frame % 2U ? "Preparing" : "0123456789AG";
            }
            validate(&state, frame == 12);
            assert(validate(&state, false).writes == 0U);
        }
    }
    struct panel_slice slice = {0};
    assert(!panel_encode_window(expected, &plan, PANEL_BANDS, bytes, &slice));
    assert(!panel_encode_window(NULL, NULL, 0, bytes, &slice));
    /* Independently rotate sparse changes near tile edges, bounds and outside the aperture. */
    const int angles[] = {-40, 0, 40, 45, 80, 90, 180, 220, 320, 359};
    for (unsigned turn = 0; turn < sizeof(angles) / sizeof(angles[0]); ++turn) {
        pilot_rotate_changed(logical, NULL, running, angles[turn], &plan);
        for (unsigned first = 0; first < 191U; ++first) {
            memcpy(last, logical, sizeof(last));
            for (unsigned i = first; i < PANEL_PIXELS; i += 191U) {
                logical[i] ^= 0x7e71U;
            }
            pilot_rotate_panel(logical, expected, angles[turn]);
            pilot_rotate_changed(logical, last, running, angles[turn], &plan);
            assert(memcmp(running, expected, sizeof(expected)) == 0);
        }
    }
    puts("PASS 17 modes, both orientations, all startup ticks and isolated pixels");
}

static void test_window_bounds(void)
{
    memset(last, 0, sizeof(last));
    memset(logical, 0, sizeof(logical));
    memset(running, 0, sizeof(running));
    /* A one-column line crosses two band boundaries. Six separate runs fit in the first band. */
    for (unsigned y = 7; y <= 16U; ++y) {
        logical[y * PANEL_WIDTH + 1U] = 0xa53cU;
    }
    for (unsigned x = 40; x < PANEL_WIDTH; x += 40U) {
        logical[6U * PANEL_WIDTH + x] = 0x1234U;
    }
    pilot_rotate_changed(logical, last, running, 0, &plan);
    assert(plan.bands[0].count == PANEL_WINDOWS_PER_BAND);
    struct panel_slice slice;
    assert(panel_encode_window(running, &plan, 0, bytes, &slice));
    assert(slice.x == 1 && slice.y == 7 && slice.width == 1 && slice.height == 10 && slice.length == 20);
    for (unsigned offset = 0; offset < slice.length; offset += 2U) {
        assert(bytes[offset] == 0xa5U && bytes[offset + 1U] == 0x3cU);
    }
    assert(!panel_encode_window(running, &plan, 1, bytes, &slice));
    assert(!panel_encode_window(running, &plan, 2, bytes, &slice));
    for (unsigned x = 40; x < PANEL_WIDTH; x += 40U) {
        assert(panel_encode_window(running, &plan, 0, bytes, &slice));
        assert(slice.x == x && slice.y == 6 && slice.width == 1 && slice.height == 1 && slice.length == 2);
        assert(bytes[0] == 0x12U && bytes[1] == 0x34U);
    }
    assert(!panel_encode_window(running, &plan, 0, bytes, &slice));

    /* Two adjacent 240 x 5 windows exceed both the strip and the SPI limit when combined. */
    plan = (struct panel_plan){.bands = {
        [0] = {.windows = {{0, 240, 3, 8}}, .count = 1},
        [1] = {.windows = {{0, 240, 8, 13}}, .count = 1},
    }};
    assert(panel_encode_window(running, &plan, 0, bytes, &slice) && slice.length == 2400);
    assert(panel_encode_window(running, &plan, 1, bytes, &slice) && slice.length == 2400);
    puts("PASS window trimming, bounded band count, vertical merge and payload cap");
}

static void test_animation(enum pilot_screen mode, const char *name)
{
    struct pilot_display state = {.screen = mode, .battery = 85, .wifi = true, .bpm_tenths = 720};
    unsigned total = 0;
    unsigned peak = 0;
    unsigned frames_over_budget = 0;
    unsigned max_writes = 0, all_writes = 0;
    (void)validate(&state, true);
    for (unsigned frame = 1; frame <= 300U; ++frame) {
        state.milliseconds = frame * 1000U / 30U;
        state.elapsed = state.milliseconds;
        state.progress = frame / 3U % 100U;
        for (unsigned index = 0; index < 120; ++index) {
            unsigned phase = (index + state.milliseconds / 16U) % 52U;
            int value = (int)((phase * 353U) % 219U) - 109;
            state.waveform[index] = (int8_t)(phase < 10 || (phase >= 23 && phase < 29)
                ? value : value / 10);
        }
        struct frame_result result = validate(&state, false);
        assert(result.writes > 0);
        total += result.wire_bytes;
        max_writes = result.writes > max_writes ? result.writes : max_writes;
        all_writes += result.writes;
        peak = result.wire_bytes > peak ? result.wire_bytes : peak;
        if (result.wire_bytes * 8U * 30U > 20000000U) {
            ++frames_over_budget;
        }
    }
    printf("TRACE %s 300 %u %u %u %u %u\n", name, total, peak, frames_over_budget, all_writes, max_writes);
}

int main(void)
{
    test_text();
    test_all_frames();
    test_window_bounds();
    test_animation(SCREEN_LIVE, "live");
    test_animation(SCREEN_ACQUIRING, "acquisition");
    test_animation(SCREEN_RECORD, "record");
    test_animation(SCREEN_REPLAY, "replay");
    test_animation(SCREEN_DEMO, "demo");
    puts("PASS byte-for-byte reconstruction after each transfer");
    return 0;
}
