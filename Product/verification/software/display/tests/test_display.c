#include "pilot_display.h"

#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TEST_SIDE              240
#define TEST_AREA              (TEST_SIDE * TEST_SIDE)
#define TEST_FACE              UINT16_C(0x0042)
#define TEST_TRACK             UINT16_C(0x1926)
#define TEST_WHITE             UINT16_C(0xf7bf)
#define TEST_ORANGE            UINT16_C(0xfd0a)
#define TEST_MINT              UINT16_C(0x8719)
#define TEST_DIM               UINT16_C(0x3a4a)
#define TEST_BLUE              UINT16_C(0x34ff)
#define TEST_GREEN             UINT16_C(0x46f2)
#define TEST_RED               UINT16_C(0xfa28)
#define TEST_CHECK(expression) test_check((expression), #expression, __LINE__)

struct test_frame
{
    uint16_t before[256];
    uint16_t pixels[TEST_AREA];
    uint16_t after[256];
};

static struct test_frame test_First;
static struct test_frame test_Second;
static struct test_frame test_Third;
static unsigned int test_Checks;
static unsigned int test_Failures;

/* The frozen SVG trace is sampled at the 120 positions accepted by the display interface. */
/* clang-format off */
static const int8_t test_Signal[120] =
{
      -7,   -6,    1,    7,    6,   -1,   -7,   -6,    1,    7,    6,    0,   -7,   -7,    0,
       7,    7,    0,   -7,   -7,   -1,    6,   10,   -7,    3,   -8,  -25,   59,  -47,    9,
      63, -125,   93,   -8,  -54,   84,  -57,    0,   15,  -12,   16,    1,   -7,   -6,   -3,
       5,    8,    3,   -5,   -8,   -3,    5,    8,    3,   -4,   -8,   -4,    4,    8,    4,
      -4,   -8,   -4,    4,    8,    4,   -3,   -8,   -5,    3,    8,    5,   -3,   -8,   -5,
       3,    6,    7,   -1,  -16,   12,  -15,    0,   57,  -84,   54,    8,  -93,  125,  -63,
      -9,   47,  -59,   25,    8,   -3,    7,  -10,   -6,    1,    7,    7,    0,   -7,   -7,
       0,    7,    7,    0,   -6,   -7,   -1,    6,    7,    1,   -6,   -7,   -1,    6,    7,
};
/* clang-format on */

static void test_check(bool condition, const char *expression, int line)
{
    ++test_Checks;

    if(!condition)
    {
        if(test_Failures < 10U)
        {
            (void)fprintf(stderr, "Line %d failed: %s\n", line, expression);
        }

        ++test_Failures;
    }
}

static struct pilot_display test_example(enum pilot_screen screen)
{
    struct pilot_display state = {0};

    state.screen = screen;
    state.milliseconds = 1200U;
    state.elapsed = (screen == SCREEN_HOLD) ? 2100U : 4200U;
    state.progress = 42U;
    state.volume = 42U;
    state.battery = 85U;
    state.confidence = (screen == SCREEN_ACQUIRING) ? 25U : 75U;
    state.bpm_tenths = 720U;
    state.filter = 1U;
    state.menu = 1U;
    state.demo = 2U;
    state.wifi = true;
    state.connected = ((screen >= SCREEN_CONNECTED) && (screen <= SCREEN_ERROR));

    (void)memcpy(state.waveform, test_Signal, sizeof(test_Signal));

    if((screen == SCREEN_ACQUIRING) || (screen == SCREEN_DEMO) || (screen == SCREEN_CONNECTED))
    {
        state.bpm_tenths = 0U;
    }

    if(screen == SCREEN_CONNECTED)
    {
        state.confidence = 0U;
    }

    return state;
}

static void test_prepare(struct test_frame *frame, int initialValue)
{
    (void)memset(frame->before, 0x5a, sizeof(frame->before));
    (void)memset(frame->after, 0xa5, sizeof(frame->after));
    (void)memset(frame->pixels, initialValue, sizeof(frame->pixels));
}

static bool test_hasIntactGuards(const struct test_frame *frame)
{
    bool intact = true;

    for(unsigned int index = 0U; index < 256U; ++index)
    {
        if((frame->before[index] != 0x5a5aU) || (frame->after[index] != 0xa5a5U))
        {
            intact = false;
        }
    }

    return intact;
}

static void test_render(const struct pilot_display *state, struct test_frame *frame)
{
    struct pilot_display snapshot;

    (void)memcpy(&snapshot, state, sizeof(snapshot));

    pilot_render(state, frame->pixels);

    TEST_CHECK(test_hasIntactGuards(frame));
    TEST_CHECK(memcmp(state, &snapshot, sizeof(snapshot)) == 0);
}

static uint16_t test_pixel(const struct test_frame *frame, int column, int row)
{
    return frame->pixels[(row * TEST_SIDE) + column];
}

static int test_count(const struct test_frame *frame, int left, int top, int width, int height, uint16_t color)
{
    int matches = 0;

    for(int row = top; row < (top + height); ++row)
    {
        for(int column = left; column < (left + width); ++column)
        {
            const uint16_t pixel = test_pixel(frame, column, row);

            if(pixel == color)
            {
                ++matches;
            }
        }
    }

    return matches;
}

static bool test_sameRows(const struct test_frame *first, const struct test_frame *second, int top, int height)
{
    const int start = (top * TEST_SIDE);
    const size_t size = ((size_t)height * TEST_SIDE * sizeof(uint16_t));

    return (memcmp(&first->pixels[start], &second->pixels[start], size) == 0);
}

static bool test_sameValue(const struct test_frame *first, const struct test_frame *second)
{
    bool same = true;

    for(int row = 69; row < 119; ++row)
    {
        const int start = ((row * TEST_SIDE) + 52);
        const int comparison = memcmp(&first->pixels[start], &second->pixels[start], 136U * sizeof(uint16_t));

        if(comparison != 0)
        {
            same = false;
        }
    }

    return same;
}

static bool test_clearEdge(const struct test_frame *frame)
{
    bool clear = true;

    for(int row = 0; row < TEST_SIDE; ++row)
    {
        for(int column = 0; column < TEST_SIDE; ++column)
        {
            const int horizontal = ((2 * column) - 239);
            const int vertical = ((2 * row) - 239);
            const int squared = ((horizontal * horizontal) + (vertical * vertical));
            const uint16_t pixel = test_pixel(frame, column, row);

            if((squared >= (216 * 216)) && (squared <= (224 * 224)) && (pixel != TEST_FACE))
            {
                clear = false;
            }

            if((squared >= (242 * 242)) && (pixel != 0U))
            {
                clear = false;
            }
        }
    }

    return clear;
}

static void test_screens(void)
{
    for(int screen = SCREEN_LIVE; screen <= SCREEN_STARTUP; ++screen)
    {
        struct pilot_display state = test_example((enum pilot_screen)screen);
        const bool hasCloud = ((screen >= SCREEN_CONNECTED) && (screen <= SCREEN_ERROR));
        const bool hasStatus = ((screen != SCREEN_STARTUP) && (screen != SCREEN_OFF));

        test_prepare(&test_First, 0x5f);
        test_prepare(&test_Second, 0xb7);
        test_render(&state, &test_First);
        test_render(&state, &test_Second);

        TEST_CHECK(test_sameRows(&test_First, &test_Second, 0, 240));
        TEST_CHECK(test_clearEdge(&test_First));
        TEST_CHECK((test_count(&test_First, 141, 22, 20, 20, TEST_FACE) < 400) == hasCloud);
        TEST_CHECK((test_count(&test_First, 80, 22, 52, 20, TEST_FACE) < 1040) == hasStatus);
        TEST_CHECK(test_count(&test_First, 50, 45, 140, 20, TEST_FACE) < 2750);
        TEST_CHECK(test_count(&test_First, 52, 67, 136, 115, TEST_FACE) < 15500);
        TEST_CHECK((test_count(&test_First, 0, 0, 240, 240, TEST_GREEN) > 0) == (screen == SCREEN_RECEIVED));

        state.rotated = true;

        test_render(&state, &test_Second);

        bool reversed = true;

        for(int index = 0; index < TEST_AREA; ++index)
        {
            if(test_First.pixels[index] != test_Second.pixels[TEST_AREA - index - 1])
            {
                reversed = false;
            }
        }

        TEST_CHECK(reversed);
    }
}

static void test_ring(void)
{
    static const unsigned int instants[] = {0U, 499U, 500U, 999U, 1000U, 1499U, 1500U, UINT_MAX};

    static const enum pilot_screen steady[] = {SCREEN_LIVE, SCREEN_CONNECTED, SCREEN_SENDING, SCREEN_RECEIVED, SCREEN_ERROR};

    static const uint16_t colors[] = {TEST_TRACK, TEST_TRACK, TEST_BLUE, TEST_GREEN, TEST_RED};

    for(unsigned int index = 0U; index < (sizeof(instants) / sizeof(instants[0])); ++index)
    {
        struct pilot_display state = test_example(SCREEN_ACQUIRING);
        const bool lit = ((instants[index] % 1000U) < 500U);
        const uint16_t expected = lit ? TEST_BLUE : TEST_TRACK;

        state.milliseconds = instants[index];

        test_render(&state, &test_First);

        TEST_CHECK(test_count(&test_First, 120, 1, 1, 6, expected) == 6);
        TEST_CHECK(test_pixel(&test_First, 120, 7) == TEST_FACE);
        TEST_CHECK(test_pixel(&test_First, 120, 0) == TEST_FACE);

        for(unsigned int mode = 0U; mode < (sizeof(steady) / sizeof(steady[0])); ++mode)
        {
            state.screen = steady[mode];

            test_render(&state, &test_First);

            TEST_CHECK(test_count(&test_First, 120, 233, 1, 6, colors[mode]) == 6);
        }
    }

    static const enum pilot_screen advancing[] = {SCREEN_RECORD, SCREEN_REPLAY, SCREEN_DEMO, SCREEN_VOLUME, SCREEN_HOLD};

    for(unsigned int index = 0U; index < (sizeof(advancing) / sizeof(advancing[0])); ++index)
    {
        struct pilot_display state = test_example(advancing[index]);

        for(unsigned int percent = 0U; percent <= 100U; ++percent)
        {
            state.progress = (state.screen == SCREEN_VOLUME) ? (100U - percent) : percent;
            state.volume = (state.screen == SCREEN_VOLUME) ? percent : (100U - percent);

            test_render(&state, &test_First);

            for(unsigned int segment = 0U; segment < 100U; ++segment)
            {
                const double radians = (((double)segment + 0.5) * 6.283185307179586 / 100.0);
                const int column = (int)(120.0 + (116.0 * sin(radians)));
                const int row = (int)(120.0 - (116.0 * cos(radians)));
                const uint16_t expected = (segment < percent) ? TEST_ORANGE : TEST_TRACK;

                TEST_CHECK(test_pixel(&test_First, column, row) == expected);
            }
        }
    }
}

static void test_status(void)
{
    struct pilot_display state = test_example(SCREEN_LIVE);

    state.wifi = false;
    state.battery = 0U;
    state.confidence = 0U;

    test_render(&state, &test_First);

    TEST_CHECK(test_count(&test_First, 112, 29, 15, 6, TEST_FACE) == 90);
    TEST_CHECK(test_count(&test_First, 106, 204, 28, 15, TEST_MINT) == 0);
    TEST_CHECK(test_count(&test_First, 106, 204, 28, 15, TEST_DIM) > 120);

    state.wifi = true;

    test_render(&state, &test_Second);

    TEST_CHECK(!test_sameRows(&test_First, &test_Second, 22, 20));
    TEST_CHECK(test_sameRows(&test_First, &test_Second, 42, 198));

    state.battery = 100U;
    state.confidence = 100U;
    state.charging = true;
    state.connected = true;

    test_render(&state, &test_First);

    TEST_CHECK(test_count(&test_First, 112, 29, 15, 6, TEST_MINT) == 90);
    TEST_CHECK(test_count(&test_First, 132, 25, 8, 14, TEST_ORANGE) > 5);
    TEST_CHECK(test_count(&test_First, 106, 204, 28, 15, TEST_MINT) > 120);
    TEST_CHECK(test_count(&test_First, 141, 22, 20, 20, TEST_FACE) < 400);

    state.screen = SCREEN_ACQUIRING;

    test_render(&state, &test_Second);

    TEST_CHECK(test_count(&test_Second, 106, 204, 28, 15, TEST_ORANGE) > 120);
    TEST_CHECK(test_count(&test_Second, 141, 22, 20, 20, TEST_FACE) < 400);

    for(int screen = SCREEN_RECORD; screen <= SCREEN_DEMO; ++screen)
    {
        state.screen = (enum pilot_screen)screen;

        test_render(&state, &test_First);

        TEST_CHECK(test_count(&test_First, 141, 22, 20, 20, TEST_FACE) == 400);
    }
}

static void test_signal(void)
{
    struct pilot_display state = test_example(SCREEN_LIVE);

    state.bpm_tenths = 0U;

    (void)memset(state.waveform, 0, sizeof(state.waveform));

    test_render(&state, &test_First);

    TEST_CHECK(test_count(&test_First, 30, 148, 180, 13, TEST_FACE) == (180 * 13));
    TEST_CHECK(test_count(&test_First, 30, 163, 180, 13, TEST_FACE) == (180 * 13));
    TEST_CHECK(test_count(&test_First, 32, 161, 176, 2, TEST_FACE) == 0);

    state.milliseconds += 1000U;
    state.elapsed += 1000U;

    test_render(&state, &test_Second);

    TEST_CHECK(test_sameRows(&test_First, &test_Second, 0, 240));

    state.waveform[0] = 127;
    state.waveform[119] = -127;
    state.bpm_tenths = 714U;

    test_render(&state, &test_Second);

    TEST_CHECK(test_count(&test_Second, 31, 150, 3, 3, TEST_FACE) < 9);
    TEST_CHECK(test_count(&test_Second, 206, 172, 3, 3, TEST_FACE) < 9);
    TEST_CHECK(!test_sameValue(&test_First, &test_Second));

    state.bpm_tenths = 710U;

    test_render(&state, &test_Third);

    TEST_CHECK(!test_sameValue(&test_Second, &test_Third));

    state.screen = SCREEN_DEMO;

    test_render(&state, &test_Second);

    TEST_CHECK(test_sameValue(&test_First, &test_Second));

    state.screen = SCREEN_ACQUIRING;

    test_render(&state, &test_Second);

    TEST_CHECK(test_sameValue(&test_First, &test_Second));

    state.screen = SCREEN_RECEIVED;
    state.bpm_tenths = 0U;

    test_render(&state, &test_Second);

    TEST_CHECK(test_count(&test_Second, 52, 154, 136, 24, TEST_FACE) == (136 * 24));

    state.bpm_tenths = 721U;

    test_render(&state, &test_Third);

    TEST_CHECK(!test_sameRows(&test_Second, &test_Third, 154, 24));
}

static void test_portalStates(void)
{
    static const char alphabet[] = "ABCDEFGHJKLNPQRSTUVXYZ0123456789";
    struct pilot_display state = test_example(SCREEN_WIFI_SETUP);
    state.notice = "Preparing";
    test_render(&state, &test_First);
    state.notice = "Wi-Fi saved";
    test_render(&state, &test_Second);
    TEST_CHECK(test_clearEdge(&test_First));
    TEST_CHECK(test_clearEdge(&test_Second));
    TEST_CHECK(!test_sameRows(&test_First, &test_Second, 119, 32));
    TEST_CHECK(test_sameRows(&test_First, &test_Second, 153, 27));
    TEST_CHECK(test_count(&test_Second, 0, 0, 240, 240, TEST_GREEN) == 0);

    for(size_t index = 0U; index < (sizeof(alphabet) - 1U); ++index)
    {
        char key[13];
        (void)memset(key, alphabet[index], sizeof(key) - 1U);
        key[12] = '\0';
        state.notice = key;
        test_render(&state, &test_First);
        TEST_CHECK(test_clearEdge(&test_First));
        TEST_CHECK(!test_sameRows(&test_First, &test_Second, 153, 27));

        key[11] = key[11] == 'V' ? 'X' : 'V';
        test_render(&state, &test_Third);
        TEST_CHECK(!test_sameRows(&test_First, &test_Third, 153, 27));
        TEST_CHECK(test_sameRows(&test_First, &test_Third, 0, 151));
    }
}

static void test_textAndNavigation(void)
{
    static const char *const notices[] = {
        "", "Send failed", "Too short", "No clip", "USB needed", "Battery low", "Rotate 180\xc2\xb0", ("Pr\xc3\xbc" "fung"),
        "Wi-Fi setup",
        "Power off",
        "A deliberately long notification that needs an ellipsis at the round edge",
        "\xe2",
        "\xe2\x80",
        "\xc3",
        "\xf0\x9f\x8e\xa7"};

    static const enum pilot_screen contexts[] = {SCREEN_SETTINGS, SCREEN_HOLD, SCREEN_ERROR};
    struct pilot_display state = test_example(SCREEN_MENU);

    for(unsigned int selected = 0U; selected < 5U; ++selected)
    {
        state.menu = selected;

        test_render(&state, &test_First);

        TEST_CHECK(test_clearEdge(&test_First));
        TEST_CHECK(test_count(&test_First, 38, 112, 164, 24, TEST_ORANGE) > 40);
        TEST_CHECK(test_count(&test_First, 38, 77, 164, 24, TEST_ORANGE) == 0);
        TEST_CHECK(test_count(&test_First, 38, 147, 164, 24, TEST_ORANGE) == 0);

        state.menu = ((selected + 1U) % 5U);

        test_render(&state, &test_Second);

        TEST_CHECK(!test_sameRows(&test_First, &test_Second, 112, 24));
    }

    for(unsigned int index = 0U; index < 3U; ++index)
    {
        state = test_example(SCREEN_FILTER);
        state.filter = index;

        test_render(&state, &test_First);

        state.filter = ((index + 1U) % 3U);

        test_render(&state, &test_Second);

        TEST_CHECK(!test_sameRows(&test_First, &test_Second, 74, 40));
        TEST_CHECK(!test_sameRows(&test_First, &test_Second, 122, 24));

        state = test_example(SCREEN_DEMO);
        state.demo = index;

        test_render(&state, &test_First);

        state.demo = ((index + 1U) % 3U);

        test_render(&state, &test_Second);

        TEST_CHECK(!test_sameRows(&test_First, &test_Second, 181, 20));
    }

    for(unsigned int context = 0U; context < 3U; ++context)
    {
        state = test_example(contexts[context]);

        test_render(&state, &test_First);

        for(unsigned int index = 0U; index < (sizeof(notices) / sizeof(notices[0])); ++index)
        {
            state.notice = notices[index];

            test_render(&state, &test_Second);

            TEST_CHECK(test_clearEdge(&test_Second));

            if(index == 0U)
            {
                TEST_CHECK(test_sameRows(&test_First, &test_Second, 0, TEST_SIDE));
            }

            if(index == 2U)
            {
                TEST_CHECK(!test_sameRows(&test_First, &test_Second, 120, 60));

                if(state.screen == SCREEN_ERROR)
                {
                    TEST_CHECK(test_count(&test_Second, 141, 22, 20, 20, TEST_FACE) == 400);
                }
            }
        }
    }

    state = test_example(SCREEN_RECORD);
    state.elapsed = 0U;

    test_render(&state, &test_First);

    state.elapsed = 10000U;

    test_render(&state, &test_Second);

    TEST_CHECK(!test_sameRows(&test_First, &test_Second, 181, 20));

    state.elapsed = UINT_MAX;

    test_render(&state, &test_Third);

    TEST_CHECK(test_sameRows(&test_Second, &test_Third, 0, TEST_SIDE));
}

static void test_limits(void)
{
    for(int screen = SCREEN_LIVE; screen <= SCREEN_STARTUP; ++screen)
    {
        struct pilot_display state = test_example((enum pilot_screen)screen);

        state.elapsed = UINT_MAX;
        state.milliseconds = UINT_MAX;
        state.progress = UINT_MAX;
        state.volume = UINT_MAX;
        state.confidence = UINT_MAX;
        state.battery = UINT_MAX;
        state.bpm_tenths = 9999U;
        state.filter = UINT_MAX;
        state.menu = UINT_MAX;
        state.demo = UINT_MAX;

        for(unsigned int index = 0U; index < 120U; ++index)
        {
            state.waveform[index] = (int8_t)(((index % 2U) == 0U) ? -128 : 127);
        }

        test_render(&state, &test_First);

        TEST_CHECK(test_clearEdge(&test_First));

        state.progress = 100U;
        state.volume = 100U;
        state.confidence = 100U;
        state.battery = 100U;

        test_render(&state, &test_Second);

        TEST_CHECK(test_sameRows(&test_First, &test_Second, 0, 240));
    }
}

static void test_rotation(void)
{
    static const int angles[] = {-40, 40, 140, 220};
    static const int columns[] = {69, 171, 170, 68};
    static const int rows[] = {58, 59, 181, 180};
    struct pilot_display state = test_example(SCREEN_LIVE);

    test_render(&state, &test_First);

    pilot_rotate_panel(test_First.pixels, test_Second.pixels, 0);

    TEST_CHECK(test_sameRows(&test_First, &test_Second, 0, TEST_SIDE));

    pilot_rotate_panel(test_First.pixels, test_Second.pixels, 180);
    pilot_rotate_panel(test_Second.pixels, test_Second.pixels, -180);

    TEST_CHECK(test_sameRows(&test_First, &test_Second, 0, TEST_SIDE));

    pilot_rotate_panel(test_First.pixels, test_Second.pixels, 90);
    pilot_rotate_panel(test_Second.pixels, test_Third.pixels, -90);

    TEST_CHECK(test_sameRows(&test_First, &test_Third, 0, TEST_SIDE));

    test_prepare(&test_First, 0);

    for(int row = 37; row <= 43; ++row)
    {
        for(int column = 117; column <= 123; ++column)
        {
            test_First.pixels[(row * TEST_SIDE) + column] = TEST_RED;
        }
    }

    for(unsigned int index = 0U; index < 4U; ++index)
    {
        pilot_rotate_panel(test_First.pixels, test_Second.pixels, angles[index]);
        pilot_rotate_panel(test_First.pixels, test_Third.pixels, angles[index] + 360);

        TEST_CHECK(test_hasIntactGuards(&test_Second));
        TEST_CHECK(test_hasIntactGuards(&test_Third));
        TEST_CHECK(test_pixel(&test_Second, columns[index], rows[index]) == TEST_RED);
        TEST_CHECK(test_pixel(&test_Second, 120, 40) == 0U);
        TEST_CHECK(test_sameRows(&test_Second, &test_Third, 0, TEST_SIDE));
    }

    pilot_rotate_panel(test_First.pixels, test_Second.pixels, INT_MIN);
    pilot_rotate_panel(test_First.pixels, test_Third.pixels, INT_MIN % 360);

    TEST_CHECK(test_sameRows(&test_Second, &test_Third, 0, TEST_SIDE));
}

static void test_interpolation(void)
{
    static const int angles[] = {-40, 40, 140, 220};

    /* Two ramps identify source coordinates. Alternating blue columns expose nearest-neighbour sampling. */
    for(int row = 0; row < TEST_SIDE; ++row)
    {
        for(int column = 0; column < TEST_SIDE; ++column)
        {
            const unsigned int red = ((unsigned int)column / 8U);
            const unsigned int green = ((unsigned int)row / 4U);
            const unsigned int blue = (((unsigned int)column % 2U) * 31U);

            test_First.pixels[(row * TEST_SIDE) + column] = (uint16_t)((red << 11U) | (green << 5U) | blue);
        }
    }

    for(unsigned int index = 0U; index < 4U; ++index)
    {
        const double radians = ((double)angles[index] * 3.141592653589793 / 180.0);
        const double cosine = cos(radians);
        const double sine = sin(radians);
        bool matches = true;

        pilot_rotate_panel(test_First.pixels, test_Second.pixels, angles[index]);

        for(int row = 0; row < TEST_SIDE; ++row)
        {
            for(int column = 0; column < TEST_SIDE; ++column)
            {
                const double horizontal = ((double)column - 119.5);
                const double vertical = ((double)row - 119.5);
                const double sourceX = (119.5 + (horizontal * cosine) + (vertical * sine));
                const double sourceY = (119.5 + (vertical * cosine) - (horizontal * sine));
                const uint16_t pixel = test_pixel(&test_Second, column, row);
                const bool outside = ((sourceX < -0.01) || (sourceY < -0.01) || (sourceX > 239.01) || (sourceY > 239.01));
                const bool inside = ((sourceX > 0.01) && (sourceY > 0.01) && (sourceX < 238.99) && (sourceY < 238.99));

                if(outside && (pixel != 0U))
                {
                    matches = false;
                }

                if(inside)
                {
                    const double blue = (31.0 * (1.0 - fabs(1.0 - fmod(sourceX, 2.0))));
                    const double redError = fabs((double)(pixel >> 11U) - (sourceX / 8.0));
                    const double greenError = fabs((double)((pixel >> 5U) & 63U) - (sourceY / 4.0));
                    const double blueError = fabs((double)(pixel & 31U) - blue);

                    if((redError > 1.0) || (greenError > 1.0) || (blueError > 1.1))
                    {
                        matches = false;
                    }
                }
            }
        }

        TEST_CHECK(matches);
        TEST_CHECK(test_hasIntactGuards(&test_Second));
    }
}

static bool test_writeFrame(FILE *stream, const struct test_frame *frame)
{
    const size_t count = fwrite(frame->pixels, sizeof(uint16_t), TEST_AREA, stream);

    return (count == TEST_AREA);
}

static bool test_outputFrames(const char *fileName)
{
    static const int angles[] = {-40, 0, 40, 140, 180, 220};
    FILE *stream = NULL;
    bool success;

#ifdef _MSC_VER
    const errno_t openResult = fopen_s(&stream, fileName, "wb");

    success = (openResult == 0);
#else
    stream = fopen(fileName, "wb");
    success = (stream != NULL);
#endif

    for(int screen = SCREEN_LIVE; (screen <= SCREEN_STARTUP) && success; ++screen)
    {
        const struct pilot_display state = test_example((enum pilot_screen)screen);

        test_render(&state, &test_First);

        success = test_writeFrame(stream, &test_First);
    }

    for(unsigned int index = 0U; (index < 11U) && success; ++index)
    {
        struct pilot_display state = test_example(SCREEN_LIVE);

        switch(index)
        {
        case 0U:
            state.connected = true;
            state.elapsed = 16500U;
            state.bpm_tenths = 733U;
            state.confidence = 100U;
            break;

        case 1U:
            state.screen = SCREEN_ERROR;
            state.notice = "Too short";
            break;

        case 2U:
            state.screen = SCREEN_HOLD;
            state.notice = "Wi-Fi setup";
            state.elapsed = 2750U;
            state.progress = 55U;
            break;

        case 3U:
            state.wifi = false;
            state.charging = true;
            state.battery = 9U;
            state.filter = 0U;
            state.bpm_tenths = 0U;
            state.confidence = 0U;

            (void)memset(state.waveform, 0, sizeof(state.waveform));
            break;

        case 4U:
            state = test_example(SCREEN_ACQUIRING);
            state.connected = true;
            state.confidence = 0U;
            state.milliseconds = 1750U;
            break;

        case 5U:
            state = test_example(SCREEN_MENU);
            state.menu = 4U;
            break;

        case 6U:
            state = test_example(SCREEN_SETTINGS);
            state.notice = "Rotate 180\xc2\xb0";
            break;

        case 7U:
            state = test_example(SCREEN_FILTER);
            state.filter = 0U;
            break;

        case 8U:
            state = test_example(SCREEN_FILTER);
            state.filter = 2U;
            break;

        case 9U:
            state = test_example(SCREEN_DEMO);
            state.demo = 0U;
            state.progress = 99U;
            break;

        default:
            state = test_example(SCREEN_VOLUME);
            state.volume = 100U;
            break;
        }

        test_render(&state, &test_First);

        success = test_writeFrame(stream, &test_First);
    }

    struct pilot_display live = test_example(SCREEN_LIVE);

    test_render(&live, &test_First);

    for(unsigned int index = 0U; (index < 6U) && success; ++index)
    {
        pilot_rotate_panel(test_First.pixels, test_Second.pixels, angles[index]);

        success = test_writeFrame(stream, &test_Second);
    }

    for(unsigned int frame = 0U; (frame < 40U) && success; ++frame)
    {
        struct pilot_display state = test_example(SCREEN_ACQUIRING);

        state.milliseconds = (frame * 50U);
        state.elapsed = state.milliseconds;

        for(unsigned int sample = 0U; sample < 120U; ++sample)
        {
            state.waveform[sample] = test_Signal[(sample + (frame * 3U)) % 120U];
        }

        test_render(&state, &test_First);

        success = test_writeFrame(stream, &test_First);
    }

    if(stream != NULL)
    {
        const int closeResult = fclose(stream);

        success = (success && (closeResult == 0));
    }

    return success;
}

int main(int argumentCount, char **arguments)
{
    test_prepare(&test_First, 0x11);
    test_prepare(&test_Second, 0x22);
    test_prepare(&test_Third, 0x33);

    test_screens();
    test_ring();
    test_status();
    test_signal();
    test_textAndNavigation();
    test_portalStates();
    test_limits();
    test_rotation();
    test_interpolation();

    if((argumentCount == 2) && (test_Failures == 0U))
    {
        const bool written = test_outputFrames(arguments[1]);

        TEST_CHECK(written);
    }

    (void)printf("B117 display: %u checks, %u failures\n", test_Checks, test_Failures);

    return (test_Failures == 0U) ? EXIT_SUCCESS : EXIT_FAILURE;
}
