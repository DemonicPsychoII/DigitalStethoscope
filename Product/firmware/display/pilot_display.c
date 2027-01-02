#include "pilot_display.h"
#include "panel.h"

#include <stddef.h>
#include <string.h>

#define DISPLAY_SIDE                   240
#define DISPLAY_CENTER                 120
#define DISPLAY_AREA                   (DISPLAY_SIDE * DISPLAY_SIDE)
#define DISPLAY_RING_RADIUS            116
#define DISPLAY_RING_WIDTH             6
#define DISPLAY_INNER_DIAMETER         ((2 * DISPLAY_RING_RADIUS) - DISPLAY_RING_WIDTH)
#define DISPLAY_OUTER_DIAMETER         ((2 * DISPLAY_RING_RADIUS) + DISPLAY_RING_WIDTH)
#define DISPLAY_RGB565(value)          ((uint16_t)((((value) >> 8U) & 0xf800U) | (((value) >> 5U) & 0x07e0U) | (((value) >> 3U) & 0x001fU)))
#define DISPLAY_FACE                   DISPLAY_RGB565(0x060b11U)
#define DISPLAY_TRACK                  DISPLAY_RGB565(0x1b2633U)
#define DISPLAY_WHITE                  DISPLAY_RGB565(0xf6f7faU)
#define DISPLAY_ORANGE                 DISPLAY_RGB565(0xffa057U)
#define DISPLAY_MINT                   DISPLAY_RGB565(0x84e1ceU)
#define DISPLAY_GREY                   DISPLAY_RGB565(0xb1c5dbU)
#define DISPLAY_DIM                    DISPLAY_RGB565(0x3a4853U)
#define DISPLAY_BLUE                   DISPLAY_RGB565(0x339dffU)
#define DISPLAY_GREEN                  DISPLAY_RGB565(0x45dc91U)
#define DISPLAY_RED                    DISPLAY_RGB565(0xff4545U)
#define DISPLAY_CORAL                  DISPLAY_RGB565(0xff756bU)
#define DISPLAY_ACQUIRING_PERIOD_MS    1000U
#define DISPLAY_RECORD_LIMIT_MS        10000U
#define DISPLAY_OFF_HOLD_MS            5000U
#define DISPLAY_MEASUREMENT_MINIMUM_MS 15000U
#define DISPLAY_FULL_COVERAGE          32U
#define DISPLAY_EM_DASH                95U
#define DISPLAY_ELLIPSIS               96U
#define DISPLAY_GLYPH_LIMIT            64U
#define DISPLAY_TRACE_FIRST_COLUMN     32
#define DISPLAY_TRACE_LAST_COLUMN      208
#define DISPLAY_TRACE_CENTER_ROW       162
#define DISPLAY_TRACE_AMPLITUDE        92
#define DISPLAY_TRACE_MAX_OFFSET       (-INT8_MIN * DISPLAY_TRACE_AMPLITUDE / INT8_MAX)
#define DISPLAY_TRACE_LEFT             (DISPLAY_TRACE_FIRST_COLUMN - 1)
#define DISPLAY_TRACE_RIGHT            (DISPLAY_TRACE_LAST_COLUMN + 1)
#define DISPLAY_TRACE_TOP              ((DISPLAY_TRACE_CENTER_ROW * 8 - DISPLAY_TRACE_MAX_OFFSET) / 8 - 1)
#define DISPLAY_TRACE_BOTTOM           ((DISPLAY_TRACE_CENTER_ROW * 8 + DISPLAY_TRACE_MAX_OFFSET) / 8 + 1)

#include "pilot_display_live_rotation.h"

enum display_font
{
    DISPLAY_FONT_LABEL,
    DISPLAY_FONT_DETAIL,
    DISPLAY_FONT_MENU,
    DISPLAY_FONT_MESSAGE,
    DISPLAY_FONT_VALUE
};

struct display_mask
{
    uint16_t offset;
    uint8_t width;
    uint8_t height;
};

struct display_glyph
{
    struct display_mask mask;
    int8_t left;
    int8_t top;
    uint16_t advanceSixteenths;
};

#include "pilot_display_assets.h"

struct display_item
{
    enum display_icon icon;
    const char *label;
};

struct display_filter
{
    enum display_icon small;
    enum display_icon large;
    const char *label;
    const char *name;
};

struct display_line
{
    uint8_t glyphs[DISPLAY_GLYPH_LIMIT];
    unsigned int length;
    int width;
    bool truncated;
};

/* clang-format off */
static const struct display_item display_Modes[] =
{
    { DISPLAY_ICON_NONE,        "LIVE"     },
    { DISPLAY_ICON_NONE,        "LIVE"     },
    { DISPLAY_ICON_RECORD_16,   "REC"      },
    { DISPLAY_ICON_LOOP_16,     "REPLAY"   },
    { DISPLAY_ICON_PLAY_16,     "DEMO"     },
    { DISPLAY_ICON_MENU_16,     "MENU"     },
    { DISPLAY_ICON_NONE,        "MEASURE"  },
    { DISPLAY_ICON_NONE,        "SENDING"  },
    { DISPLAY_ICON_NONE,        "RECEIVED" },
    { DISPLAY_ICON_NONE,        "ERROR"    },
    { DISPLAY_ICON_NONE,        "WI-FI"    },
    { DISPLAY_ICON_NONE,        "OFF"      },
    { DISPLAY_ICON_SETTINGS_16, "SETTINGS" },
    { DISPLAY_ICON_NONE,        "VOLUME"   },
    { DISPLAY_ICON_NONE,        "FILTER"   },
    { DISPLAY_ICON_NONE,        "HOLD"     },
    { DISPLAY_ICON_NONE,        "START"    }
};

static const struct display_item display_Menu[] =
{
    { DISPLAY_ICON_MICROPHONE_18, "Live listening" },
    { DISPLAY_ICON_LOOP_18,       "My recording"   },
    { DISPLAY_ICON_PLAY_18,       "Demo library"   },
    { DISPLAY_ICON_CLOUD_18,      "Measure"        },
    { DISPLAY_ICON_SETTINGS_18,   "Settings"       }
};

static const struct display_filter display_Filters[] =
{
    { DISPLAY_ICON_WIDE_18,  DISPLAY_ICON_WIDE_36,  "RAW",    "Raw"    },
    { DISPLAY_ICON_HEART_18, DISPLAY_ICON_HEART_36, "MURMUR", "Murmur" },
    { DISPLAY_ICON_PULSE_18, DISPLAY_ICON_PULSE_36, "BPM",    "BPM"    }
};

static const char *const display_Demos[] = { "Heart", "Murmur", "Breathing" };
/* clang-format on */

static unsigned int display_limitPercent(unsigned int value)
{
    return (value > 100U) ? 100U : value;
}

static uint16_t display_blend(uint16_t background, uint16_t foreground, unsigned int coverage)
{
    /* Five spare bits per RGB565 channel let one multiply handle all three channels. */
    const uint32_t mask = UINT32_C(0x07e0f81f);
    const uint32_t back = ((((uint32_t)background << 16U) | background) & mask);
    const uint32_t front = ((((uint32_t)foreground << 16U) | foreground) & mask);
    const uint32_t weighted = ((back * (DISPLAY_FULL_COVERAGE - coverage)) + (front * coverage) + UINT32_C(0x02008010));
    const uint32_t channels = ((weighted >> 5U) & mask);

    return (uint16_t)(channels | (channels >> 16U));
}

static uint16_t display_statusColor(const struct pilot_display *state)
{
    uint16_t color = DISPLAY_TRACK;

    switch(state->screen)
    {
    case SCREEN_ACQUIRING:
    case SCREEN_SENDING:
        color = DISPLAY_BLUE;
        break;

    case SCREEN_RECEIVED:
        color = DISPLAY_GREEN;
        break;

    case SCREEN_ERROR:
        color = DISPLAY_RED;
        break;

    default:
        break;
    }

    return color;
}

static unsigned int display_edgeCoverage(int squaredDistance, int diameter)
{
    const int lower = ((diameter - 1) * (diameter - 1));
    const int span = (4 * diameter);
    const int distance = (squaredDistance - lower);

    return (unsigned int)(((distance * (int)DISPLAY_FULL_COVERAGE) + (span / 2)) / span);
}

static void display_drawFace(const struct pilot_display *state, uint16_t *pixels)
{
    /* One quadrant in one-percent increments, scaled by 32768. */
    static const uint16_t sine[] = {
        0, 2058, 4107, 6140, 8149, 10126, 12063, 13952, 15786, 17558, 19261, 20887, 22431, 23887, 25248, 26510, 27667, 28715, 29649, 30467, 31164, 31739, 32188, 32510, 32703, 32768};
    const bool showsProgress = ((state->screen == SCREEN_RECORD) || (state->screen == SCREEN_REPLAY) || (state->screen == SCREEN_DEMO) || (state->screen == SCREEN_HOLD) ||
                                ((state->screen == SCREEN_STARTUP) && (state->notice != NULL)));
    const unsigned int progress = (state->screen == SCREEN_VOLUME) ? display_limitPercent(state->volume) : (showsProgress ? display_limitPercent(state->progress) : 0U);
    const unsigned int completed = (progress / 25U);
    const unsigned int part = (progress % 25U);
    const unsigned int phase = (state->milliseconds % DISPLAY_ACQUIRING_PERIOD_MS);
    const bool blinkOff = ((state->screen == SCREEN_ACQUIRING) && (phase >= (DISPLAY_ACQUIRING_PERIOD_MS / 2U)));
    const uint16_t ring = blinkOff ? DISPLAY_TRACK : display_statusColor(state);
    const int ringStart = (DISPLAY_INNER_DIAMETER - 1);
    const int solidStart = (DISPLAY_INNER_DIAMETER + 1);
    const int solidEnd = (DISPLAY_OUTER_DIAMETER - 1);
    const int ringEnd = (DISPLAY_OUTER_DIAMETER + 1);
    const int diskEnd = (DISPLAY_SIDE + 1);
    uint16_t sectors[4];

    for(unsigned int sector = 0U; sector < 4U; ++sector)
    {
        sectors[sector] = (sector < completed) ? DISPLAY_ORANGE : ring;
    }

    /* Odd half-pixel coordinates centre the 6 px stroke between radii 113 and 119. */
    for(int row = 0; row < DISPLAY_CENTER; ++row)
    {
        const int north = (DISPLAY_CENTER - 1 - row);
        const int south = (DISPLAY_CENTER + row);
        const int vertical = ((2 * row) + 1);

        for(int column = 0; column < DISPLAY_CENTER; ++column)
        {
            const int west = (DISPLAY_CENTER - 1 - column);
            const int east = (DISPLAY_CENTER + column);
            const int horizontal = ((2 * column) + 1);
            const int squared = ((vertical * vertical) + (horizontal * horizontal));
            if((squared > (ringStart * ringStart)) && (squared < (ringEnd * ringEnd)))
            {
                unsigned int coverage;

                if(squared < (solidStart * solidStart))
                {
                    coverage = display_edgeCoverage(squared, DISPLAY_INNER_DIAMETER);
                }
                else if(squared > (solidEnd * solidEnd))
                {
                    coverage = (DISPLAY_FULL_COVERAGE - display_edgeCoverage(squared, DISPLAY_OUTER_DIAMETER));
                }
                else
                {
                    coverage = DISPLAY_FULL_COVERAGE;
                }

                if(part != 0U)
                {
                    const int distance = ((vertical * (int)sine[part]) - (horizontal * (int)sine[25U - part]));
                    const int opacity = ((distance + 32768) / 2048);
                    const unsigned int clipped = (opacity < 0) ? 0U : ((opacity > 32) ? 32U : (unsigned int)opacity);

                    sectors[completed] = display_blend(ring, DISPLAY_ORANGE, clipped);
                }

                pixels[(north * DISPLAY_SIDE) + east] = display_blend(DISPLAY_FACE, sectors[0], coverage);
                pixels[(east * DISPLAY_SIDE) + south] = display_blend(DISPLAY_FACE, sectors[1], coverage);
                pixels[(south * DISPLAY_SIDE) + west] = display_blend(DISPLAY_FACE, sectors[2], coverage);
                pixels[(west * DISPLAY_SIDE) + north] = display_blend(DISPLAY_FACE, sectors[3], coverage);
            }
            else
            {
                uint16_t color;

                if(squared >= (diskEnd * diskEnd))
                {
                    color = 0U;
                }
                else if(squared > (ringEnd * ringEnd))
                {
                    const unsigned int coverage = (DISPLAY_FULL_COVERAGE - display_edgeCoverage(squared, DISPLAY_SIDE));

                    color = display_blend(0U, DISPLAY_FACE, coverage);
                }
                else
                {
                    color = DISPLAY_FACE;
                }

                pixels[(north * DISPLAY_SIDE) + east] = color;
                pixels[(north * DISPLAY_SIDE) + west] = color;
                pixels[(south * DISPLAY_SIDE) + east] = color;
                pixels[(south * DISPLAY_SIDE) + west] = color;
            }
        }
    }
}

static void display_drawMask(uint16_t *pixels, int left, int top, const struct display_mask *mask, uint16_t color)
{
    const int right = (left + mask->width);
    const int bottom = (top + mask->height);
    unsigned int index = 0U;

    if((left >= 0) && (top >= 0) && (right <= DISPLAY_SIDE) && (bottom <= DISPLAY_SIDE))
    {
        for(int row = top; row < bottom; ++row)
        {
            for(int column = left; column < right; ++column)
            {
                const uint8_t pair = display_AlphaPairs[mask->offset + (index / 2U)];
                const bool highNibble = ((index % 2U) == 0U);
                const unsigned int alpha = highNibble ? ((unsigned int)pair >> 4U) : ((unsigned int)pair & 15U);

                if(alpha != 0U)
                {
                    const unsigned int coverage = (((alpha * DISPLAY_FULL_COVERAGE) + 7U) / 15U);
                    const int position = ((row * DISPLAY_SIDE) + column);

                    pixels[position] = display_blend(pixels[position], color, coverage);
                }

                ++index;
            }
        }
    }
}

static void display_drawIcon(uint16_t *pixels, enum display_icon icon, int centerX, int centerY, uint16_t color)
{
    const struct display_mask *mask = &display_Icons[icon];

    display_drawMask(pixels, centerX - (mask->width / 2), centerY - (mask->height / 2), mask, color);
}

static uint8_t display_nextGlyph(const char **cursor)
{
    const unsigned char *source = (const unsigned char *)*cursor;
    const unsigned int first = source[0];
    unsigned int glyph = ('?' - ' ');

    ++source;

    if((first >= 32U) && (first <= 126U))
    {
        glyph = (first - 32U);
    }
    else if((first == 0xc3U) || (first == 0xc2U))
    {
        const unsigned int second = source[0];

        if((second >= 0x80U) && (second <= 0xbfU))
        {
            static const unsigned char german[] = {0x84U, 0x96U, 0x9cU, 0xa4U, 0xb6U, 0xbcU, 0x9fU};

            ++source;

            if(first == 0xc3U)
            {
                for(unsigned int index = 0U; index < sizeof(german); ++index)
                {
                    if(second == german[index])
                    {
                        glyph = (DISPLAY_ELLIPSIS + 1U + index);
                    }
                }
            }
            else if(second == 0xb0U)
            {
                glyph = (DISPLAY_ELLIPSIS + 8U);
            }
            else
            {
                glyph = ('?' - ' ');
            }
        }
    }
    else if((first == 0xe2U) && (source[0] == 0x80U) && (source[1] >= 0x80U) && (source[1] <= 0xbfU))
    {
        switch(source[1])
        {
        case 0x94U:
            glyph = DISPLAY_EM_DASH;
            break;

        case 0xa6U:
            glyph = DISPLAY_ELLIPSIS;
            break;

        case 0x90U:
        case 0x91U:
        case 0x93U:
            glyph = ('-' - ' ');
            break;

        default:
            break;
        }

        source += 2;
    }
    else
    {
        unsigned int remaining = (first >= 0xf0U) ? 3U : ((first >= 0xe0U) ? 2U : 0U);

        while((remaining > 0U) && (source[0] >= 0x80U) && (source[0] <= 0xbfU))
        {
            ++source;
            --remaining;
        }
    }

    *cursor = (const char *)source;

    return (uint8_t)glyph;
}

static void display_fitLine(struct display_line *line, const char *text, enum display_font font, int width)
{
    const struct display_glyph *alphabet = display_Glyphs[font];
    const int limit = (width * 16);
    const char *cursor = text;

    line->width = 0;
    line->length = 0U;
    line->truncated = false;

    while((*cursor != '\0') && (line->length < DISPLAY_GLYPH_LIMIT) && !line->truncated)
    {
        const uint8_t index = display_nextGlyph(&cursor);
        const int advance = alphabet[index].advanceSixteenths;

        if((line->width + advance) <= limit)
        {
            line->glyphs[line->length] = index;
            ++line->length;
            line->width += advance;
        }
        else
        {
            line->truncated = true;
        }
    }

    if((line->truncated || (*cursor != '\0')) && (font == DISPLAY_FONT_DETAIL))
    {
        const int ellipsisWidth = alphabet[DISPLAY_ELLIPSIS].advanceSixteenths;

        while((line->length > 0U) && (((line->width + ellipsisWidth) > limit) || (line->length == DISPLAY_GLYPH_LIMIT)))
        {
            --line->length;
            line->width -= alphabet[line->glyphs[line->length]].advanceSixteenths;
        }

        line->glyphs[line->length] = DISPLAY_ELLIPSIS;
        ++line->length;
        line->width += ellipsisWidth;
    }
}

static void display_drawLine(uint16_t *pixels, int centerY, enum display_font font, uint16_t color, enum display_icon icon, const char *text)
{
    const int iconSpace = (icon == DISPLAY_ICON_NONE) ? 0 : (display_Icons[icon].width - 2 + 8);
    const int limit = (centerY >= 190) ? 140 : ((centerY >= 150) ? 178 : 198);
    struct display_line line;
    int position;

    display_fitLine(&line, text, font, limit - iconSpace);

    if(line.truncated && (font == DISPLAY_FONT_MESSAGE))
    {
        font = DISPLAY_FONT_DETAIL;

        display_fitLine(&line, text, font, limit - iconSpace);
    }

    if(icon != DISPLAY_ICON_NONE)
    {
        const int textWidth = (((line.width + 15) / 16) + 2);
        const int iconCenter = (DISPLAY_CENTER - ((textWidth + 8) / 2));

        display_drawIcon(pixels, icon, iconCenter, centerY, color);
    }

    position = ((DISPLAY_CENTER * 16) + (iconSpace * 8) - (line.width / 2));

    for(unsigned int index = 0U; index < line.length; ++index)
    {
        const struct display_glyph *glyph = &display_Glyphs[font][line.glyphs[index]];

        display_drawMask(pixels, ((position + 8) / 16) + glyph->left, centerY + glyph->top, &glyph->mask, color);

        position += glyph->advanceSixteenths;
    }
}

static bool display_noticeMatches(const char *notice, const char *label)
{
    bool matches = (notice != NULL);

    if(matches)
    {
        while((*notice != '\0') && (*notice == *label))
        {
            ++notice;
            ++label;
        }

        matches = (*notice == *label);
    }

    return matches;
}

static bool display_hasNotice(const struct pilot_display *state)
{
    return ((state->notice != NULL) && (state->notice[0] != '\0'));
}

static bool display_isDeliveryFailure(const struct pilot_display *state)
{
    bool failed = false;

    if(state->screen == SCREEN_ERROR)
    {
        const bool hasNotice = display_hasNotice(state);
        const bool sendFailed = display_noticeMatches(state->notice, "Send failed");

        failed = (!hasNotice || sendFailed);
    }

    return failed;
}

static bool display_isMeasuring(const struct pilot_display *state)
{
    return (state->connected && ((state->screen == SCREEN_LIVE) || (state->screen == SCREEN_ACQUIRING)));
}

static void display_drawStatus(const struct pilot_display *state, uint16_t *pixels)
{
    const bool measuring = display_isMeasuring(state);
    const bool delivering = ((state->screen == SCREEN_SENDING) || (state->screen == SCREEN_RECEIVED));
    const bool failed = display_isDeliveryFailure(state);
    const enum display_icon wireless = state->wifi ? DISPLAY_ICON_WIFI_18 : DISPLAY_ICON_OFFLINE_18;
    const unsigned int battery = display_limitPercent(state->battery);
    const int fill = (int)(((battery * 15U) + 99U) / 100U);

    display_drawIcon(pixels, wireless, 89, 32, DISPLAY_GREY);
    display_drawIcon(pixels, DISPLAY_ICON_BATTERY, 120, 32, DISPLAY_GREY);

    for(int row = 29; row < 35; ++row)
    {
        for(int column = 112; column < (112 + fill); ++column)
        {
            pixels[(row * DISPLAY_SIDE) + column] = DISPLAY_MINT;
        }
    }

    if(state->charging)
    {
        display_drawIcon(pixels, DISPLAY_ICON_CHARGING, 136, 32, DISPLAY_ORANGE);
    }

    if(measuring || delivering || failed || (state->screen == SCREEN_CONNECTED))
    {
        const uint16_t cloud = (delivering || failed) ? display_statusColor(state) : DISPLAY_GREY;

        display_drawIcon(pixels, DISPLAY_ICON_CLOUD_18, 151, 32, cloud);
    }
}

static void display_drawMode(const struct pilot_display *state, uint16_t *pixels)
{
    const bool measuring = display_isMeasuring(state);
    const bool demoOverlay = ((state->screen == SCREEN_FILTER || state->screen == SCREEN_VOLUME ||
                              state->screen == SCREEN_MENU) && display_noticeMatches(state->notice, "DEMO"));
    const struct display_item *mode = &display_Modes[demoOverlay ? SCREEN_DEMO :
                                                    measuring ? SCREEN_CONNECTED : state->screen];
    const uint16_t status = display_statusColor(state);
    uint16_t color;

    if((state->screen == SCREEN_RECORD) || (state->screen == SCREEN_ERROR))
    {
        color = DISPLAY_CORAL;
    }
    else if(state->screen == SCREEN_DEMO || demoOverlay)
    {
        color = DISPLAY_ORANGE;
    }
    else
    {
        color = (status == DISPLAY_TRACK) ? DISPLAY_MINT : status;
    }

    display_drawLine(pixels, 55, DISPLAY_FONT_LABEL, color, mode->icon, mode->label);
}

static void display_drawConfidence(const struct pilot_display *state, uint16_t *pixels)
{
    const unsigned int confidence = display_limitPercent(state->confidence);
    const unsigned int activeBars = (((4U * confidence) + 50U) / 100U);
    const uint16_t activeColor = (state->screen == SCREEN_ACQUIRING) ? DISPLAY_ORANGE : DISPLAY_MINT;

    for(int bar = 0; bar < 4; ++bar)
    {
        const uint16_t color = ((unsigned int)bar < activeBars) ? activeColor : DISPLAY_DIM;
        const int left = (107 + (7 * bar));
        const int top = (214 - (3 * bar));

        for(int row = top; row < 218; ++row)
        {
            for(int column = left; column < (left + 5); ++column)
            {
                const bool corner = (((column == left) || (column == (left + 4))) && ((row == top) || (row == 217)));

                pixels[(row * DISPLAY_SIDE) + column] = corner ? display_blend(DISPLAY_FACE, color, 25U) : color;
            }
        }
    }
}

static void display_drawTraceSegment(uint16_t *pixels, int startX, int startY, int endX, int endY,
                                     bool rotated)
{
    /* Coverage for a 1.6 px round stroke, indexed by squared distance in eighths of a pixel. */
    static const uint8_t coverage[] = {
        32, 32, 32, 32, 32, 32, 32, 31, 30, 30, 29, 28, 28, 27, 27, 26, 26, 25, 25, 24, 24, 23, 23, 22, 22, 22, 21, 21, 20, 20, 20, 19, 19, 19, 18, 18, 18, 17, 17, 17, 16, 16, 16, 15, 15, 15, 14, 14, 14, 14, 13, 13, 13, 12, 12, 12, 12, 11, 11, 11, 11, 10, 10, 10, 10, 9, 9, 9, 9, 8, 8, 8, 8, 7, 7, 7, 7, 6, 6, 6, 6, 6, 5, 5, 5, 5, 5, 4, 4, 4, 4, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1};
    const int deltaX = (endX - startX);
    const int deltaY = (endY - startY);
    const int lengthSquared = ((deltaX * deltaX) + (deltaY * deltaY));
    const int top = (((startY < endY) ? startY : endY) / 8 - 1);
    const int bottom = (((startY > endY) ? startY : endY) / 8 + 1);
    const int left = ((startX / 8) - 1);
    const int right = ((endX / 8) + 1);
    const int columnStep = rotated ? -1 : 1;

    for(int row = top; row <= bottom; ++row)
    {
        const int vertical = ((row * 8) + 4 - startY);
        const int first = row * DISPLAY_SIDE + left;
        int position = rotated ? DISPLAY_AREA - 1 - first : first;

        for(int column = left; column <= right; ++column, position += columnStep)
        {
            const int horizontal = ((column * 8) + 4 - startX);
            const int projection = ((horizontal * deltaX) + (vertical * deltaY));
            int squared;

            if(projection <= 0)
            {
                squared = ((horizontal * horizontal) + (vertical * vertical));
            }
            else if(projection >= lengthSquared)
            {
                const int offsetX = (horizontal - deltaX);
                const int offsetY = (vertical - deltaY);

                squared = ((offsetX * offsetX) + (offsetY * offsetY));
            }
            else
            {
                const int cross = ((horizontal * deltaY) - (vertical * deltaX));

                squared = (((cross * cross) + (lengthSquared / 2)) / lengthSquared);
            }

            if((unsigned int)squared < sizeof(coverage))
            {
                const uint16_t color = display_blend(DISPLAY_FACE, DISPLAY_ORANGE, coverage[squared]);

                /* Shared end caps take the larger coverage to avoid bright dots at sample boundaries. */
                if(color > pixels[position])
                {
                    pixels[position] = color;
                }
            }
        }
    }
}

static void display_drawWaveform(const struct pilot_display *state, uint16_t *pixels, bool rotated)
{
    const int width = (DISPLAY_TRACE_LAST_COLUMN - DISPLAY_TRACE_FIRST_COLUMN);
    int previousX = (DISPLAY_TRACE_FIRST_COLUMN * 8);
    int previousY = ((DISPLAY_TRACE_CENTER_ROW * 8) - (((int)state->waveform[0] * DISPLAY_TRACE_AMPLITUDE) / INT8_MAX));

    for(int index = 1; index < 120; ++index)
    {
        const int nextX = ((DISPLAY_TRACE_FIRST_COLUMN * 8) + (((index * width * 8) + 59) / 119));
        const int nextY = ((DISPLAY_TRACE_CENTER_ROW * 8) - (((int)state->waveform[index] * DISPLAY_TRACE_AMPLITUDE) / INT8_MAX));

        display_drawTraceSegment(pixels, previousX, previousY, nextX, nextY, rotated);

        previousX = nextX;
        previousY = nextY;
    }
}

/* Reflect the opposite inclusive endpoints about (119.5, 119.5). */
static void display_traceBounds(bool rotated, int *left, int *top, int *right, int *bottom)
{
    *left = rotated ? DISPLAY_SIDE - 1 - DISPLAY_TRACE_RIGHT : DISPLAY_TRACE_LEFT;
    *top = rotated ? DISPLAY_SIDE - 1 - DISPLAY_TRACE_BOTTOM : DISPLAY_TRACE_TOP;
    *right = rotated ? DISPLAY_SIDE - 1 - DISPLAY_TRACE_LEFT : DISPLAY_TRACE_RIGHT;
    *bottom = rotated ? DISPLAY_SIDE - 1 - DISPLAY_TRACE_TOP : DISPLAY_TRACE_BOTTOM;
}

void pilot_render_live_waveform(const struct pilot_display *state, uint16_t *pixels)
{
    int left, top, right, bottom;
    display_traceBounds(state->rotated, &left, &top, &right, &bottom);
    /* The trace bounds include the stroke margin for every int8_t sample. The Live
     * labels, icons and ring lie outside this rectangle of solid face colour. */
    for(int row = top; row <= bottom; ++row)
    {
        for(int column = left; column <= right; ++column)
        {
            pixels[row * DISPLAY_SIDE + column] = DISPLAY_FACE;
        }
    }

    display_drawWaveform(state, pixels, state->rotated);
}

static void display_formatNumber(char text[16], unsigned int tenths, bool keepFraction, const char *suffix)
{
    const unsigned int whole = (tenths / 10U);
    const unsigned int fraction = (tenths % 10U);
    unsigned int length = 0U;

    if(whole >= 100U)
    {
        text[length] = (char)('0' + (whole / 100U));
        ++length;
    }

    if(whole >= 10U)
    {
        text[length] = (char)('0' + ((whole / 10U) % 10U));
        ++length;
    }

    text[length] = (char)('0' + (whole % 10U));
    ++length;

    if(keepFraction || (fraction != 0U))
    {
        text[length] = '.';
        text[length + 1U] = (char)('0' + fraction);
        length += 2U;
    }

    while((*suffix != '\0') && (length < 15U))
    {
        text[length] = *suffix;
        ++length;
        ++suffix;
    }

    text[length] = '\0';
}

static bool display_hasRate(const struct pilot_display *state)
{
    return ((state->bpm_tenths > 0U) && (state->bpm_tenths <= 9999U) && (state->screen != SCREEN_ACQUIRING) && (state->screen != SCREEN_DEMO));
}

static bool display_canFinishMeasurement(const struct pilot_display *state, bool hasRate)
{
    return (state->connected && hasRate && (state->elapsed >= DISPLAY_MEASUREMENT_MINIMUM_MS));
}

bool pilot_live_layout_matches(const struct pilot_display *state, const struct pilot_live_layout *previous,
                               struct pilot_live_layout *current)
{
    if((state->screen != SCREEN_LIVE) || (state->notice != NULL))
    {
        *current = (struct pilot_live_layout){0};
        return false;
    }

    *current = (struct pilot_live_layout){
        .eligible = true,
        .battery = state->battery,
        .confidence = state->confidence,
        .bpm_tenths = state->bpm_tenths,
        .filter = state->filter,
        .wifi = state->wifi,
        .connected = state->connected,
        .charging = state->charging,
        .finish_prompt = display_canFinishMeasurement(state, display_hasRate(state)),
        .rotated = state->rotated,
    };

    /* Live has a steady ring. The measurement prompt is its only timed layout change. */
    return previous->eligible && (current->battery == previous->battery) &&
           (current->confidence == previous->confidence) && (current->bpm_tenths == previous->bpm_tenths) &&
           (current->filter == previous->filter) && (current->wifi == previous->wifi) &&
           (current->connected == previous->connected) && (current->charging == previous->charging) &&
           (current->finish_prompt == previous->finish_prompt) && (current->rotated == previous->rotated);
}

static void display_drawSignal(const struct pilot_display *state, uint16_t *pixels, const struct display_filter *filter)
{
    const bool hasRate = display_hasRate(state);
    const char *value = "\xe2\x80\x94 \xe2\x80\x94";
    const char *label = filter->label;
    enum display_icon icon = DISPLAY_ICON_NONE;
    char number[16];

    if(hasRate)
    {
        display_formatNumber(number, state->bpm_tenths, false, "");

        value = number;
    }

    display_drawLine(pixels, 94, DISPLAY_FONT_VALUE, DISPLAY_WHITE, DISPLAY_ICON_NONE, value);
    display_drawLine(pixels, 134, DISPLAY_FONT_LABEL, DISPLAY_GREY, DISPLAY_ICON_PULSE_17, "BPM");
    display_drawWaveform(state, pixels, false);

    switch(state->screen)
    {
    case SCREEN_ACQUIRING:
        label = "Finding pulse";
        break;

    case SCREEN_RECORD:
    {
        const unsigned int elapsed = (state->elapsed < DISPLAY_RECORD_LIMIT_MS) ? state->elapsed : DISPLAY_RECORD_LIMIT_MS;

        display_formatNumber(number, elapsed / 100U, true, " / 10 s");

        label = number;
        break;
    }

    case SCREEN_REPLAY:
        label = "Loop";
        break;

    case SCREEN_DEMO:
        label = (state->demo < 3U) ? display_Demos[state->demo] : "Demo library";
        if(display_noticeMatches(state->notice, "DEMO"))
        {
            icon = filter->small;
        }
        break;

    case SCREEN_CONNECTED:
        label = display_hasNotice(state) ? state->notice :
                state->wifi ? "Press to measure" : "Wi-Fi offline";
        break;

    case SCREEN_SENDING:
        if(display_noticeMatches(state->notice, "Tap to cancel"))
        {
            label = state->notice;
        }
        else
        {
            icon = filter->small;
        }
        break;

    case SCREEN_LIVE:
        if(display_noticeMatches(state->notice, "Preparing clip"))
        {
            label = state->notice;
        }
        else if(display_canFinishMeasurement(state, hasRate))
        {
            label = "Press to finish";
        }
        else
        {
            icon = filter->small;
        }

        break;

    default:
        icon = filter->small;
        break;
    }

    display_drawLine(pixels, 191, DISPLAY_FONT_LABEL, DISPLAY_WHITE, icon, label);

    if((state->screen == SCREEN_LIVE) || (state->screen == SCREEN_ACQUIRING) || (state->screen == SCREEN_CONNECTED))
    {
        display_drawConfidence(state, pixels);
    }
}

static void display_drawMenu(const struct pilot_display *state, uint16_t *pixels)
{
    const unsigned int selected = (state->menu % 5U);

    for(unsigned int row = 0U; row < 3U; ++row)
    {
        const struct display_item *item = &display_Menu[(selected + row + 4U) % 5U];
        const uint16_t color = (row == 1U) ? DISPLAY_ORANGE : DISPLAY_GREY;

        display_drawLine(pixels, 89 + ((int)row * 35), DISPLAY_FONT_MENU, color, item->icon, item->label);
    }

    display_drawLine(pixels, 194, DISPLAY_FONT_LABEL, DISPLAY_WHITE, DISPLAY_ICON_NONE, "Press to select");
}

static void display_drawMessage(const struct pilot_display *state, uint16_t *pixels, const struct display_filter *filter)
{
    const bool hasNotice = display_hasNotice(state);
    const bool hasRate = display_hasRate(state);
    const bool setupOnRelease = display_noticeMatches(state->notice, "Wi-Fi setup");
    const bool deliveryFailure = display_isDeliveryFailure(state);
    enum display_icon icon = DISPLAY_ICON_NONE;
    uint16_t color = DISPLAY_ORANGE;
    const char *message = "";
    const char *detail = NULL;
    char number[16];

    switch(state->screen)
    {
    case SCREEN_RECEIVED:
        icon = DISPLAY_ICON_ACKNOWLEDGED_36;
        color = DISPLAY_GREEN;
        message = "BPM delivered";

        if(hasRate)
        {
            display_formatNumber(number, state->bpm_tenths, false, " BPM");

            detail = number;
        }

        break;

    case SCREEN_ERROR:
        icon = DISPLAY_ICON_ERROR_36;
        color = DISPLAY_RED;
        message = hasNotice ? state->notice : "Send failed";
        detail = deliveryFailure ? "Check network" : NULL;
        break;

    case SCREEN_WIFI_SETUP:
        icon = DISPLAY_ICON_WIFI_36;
        if(display_noticeMatches(state->notice, "Preparing") ||
           display_noticeMatches(state->notice, "Wi-Fi saved"))
        {
            message = state->notice;
            detail = "Press to exit";
        }
        else
        {
            message = hasNotice ? "Setup key" : "Setup portal";
            detail = hasNotice ? state->notice : "Press to exit";
        }
        break;

    case SCREEN_OFF:
        icon = DISPLAY_ICON_POWER_36;
        message = "Hold 2 s";
        detail = "to start";
        break;

    case SCREEN_SETTINGS:
        icon = DISPLAY_ICON_SETTINGS_36;
        message = hasNotice ? state->notice : "Wi-Fi setup";
        detail = hasNotice ? "Press to select" : "Hold 2 s";
        break;

    case SCREEN_VOLUME:
        display_formatNumber(number, display_limitPercent(state->volume) * 10U, false, "%");

        icon = DISPLAY_ICON_VOLUME_36;
        message = number;
        detail = "Headphones";
        break;

    case SCREEN_FILTER:
        icon = filter->large;
        message = filter->name;
        detail = "Listening filter";
        break;

    case SCREEN_HOLD:
        if(setupOnRelease)
        {
            icon = DISPLAY_ICON_WIFI_36;
            message = state->notice;
            detail = "Release to enter";
        }
        else
        {
            const unsigned int elapsed = (state->elapsed < DISPLAY_OFF_HOLD_MS) ? state->elapsed : DISPLAY_OFF_HOLD_MS;

            display_formatNumber(number, (elapsed / 1000U) * 10U, false, " / 5 s");

            icon = DISPLAY_ICON_POWER_36;
            message = number;
            detail = hasNotice ? state->notice : "Power off";
        }

        break;

    case SCREEN_STARTUP:
        icon = DISPLAY_ICON_PULSE_36;
        message = (!hasNotice || state->progress >= 66U) ? "A U R A" : "";
        break;

    default:
        break;
    }

    display_drawIcon(pixels, icon, 120, 94, color);
    display_drawLine(pixels, 135, DISPLAY_FONT_MESSAGE, DISPLAY_WHITE, DISPLAY_ICON_NONE, message);

    if(detail != NULL)
    {
        display_drawLine(pixels, 166, DISPLAY_FONT_DETAIL, DISPLAY_GREY, DISPLAY_ICON_NONE, detail);
    }
}

static void display_drawStartupTrace(const struct pilot_display *state, uint16_t *pixels)
{
    static const int8_t pulse[] = {0, 0, 0, -2, -5, -2, 0, 1, 0, 0, -5, 6, 14, -18, 8, 0,
                                    0, -1, -3, -6, -7, -5, -2, 0, 0, 0, 0, 0};
    unsigned int segments = display_limitPercent(state->progress) * 27U / 67U;
    if(segments > 27U)
    {
        segments = 27U;
    }
    int scale = state->progress < 70U ? 8 : (100 - (int)display_limitPercent(state->progress)) * 8 / 30;
    for(unsigned int index = 0; index < segments && scale; ++index)
    {
        int x = (66 + 4*(int)index) * 8;
        display_drawTraceSegment(pixels, x, 166 * 8 + pulse[index] * scale,
                                 x + 32, 166 * 8 + pulse[index + 1U] * scale, false);
    }
}

static void display_flip(uint16_t *pixels)
{
    for(int offset = 0; offset < (DISPLAY_AREA / 2); ++offset)
    {
        const int opposite = (DISPLAY_AREA - 1 - offset);
        const uint16_t saved = pixels[offset];

        pixels[offset] = pixels[opposite];
        pixels[opposite] = saved;
    }
}

void pilot_render(const struct pilot_display *state, uint16_t *pixels)
{
    const unsigned int selectedFilter = (state->filter < 3U) ? state->filter : 0U;
    const struct display_filter *filter = &display_Filters[selectedFilter];

    display_drawFace(state, pixels);

    if((unsigned int)state->screen <= (unsigned int)SCREEN_STARTUP)
    {
        if((state->screen != SCREEN_OFF) && (state->screen != SCREEN_STARTUP))
        {
            display_drawStatus(state, pixels);
        }

        display_drawMode(state, pixels);

        if(state->screen == SCREEN_MENU)
        {
            display_drawMenu(state, pixels);
        }
        else if(state->screen <= SCREEN_SENDING)
        {
            display_drawSignal(state, pixels, filter);
        }
        else
        {
            display_drawMessage(state, pixels, filter);
            if(state->screen == SCREEN_STARTUP && display_hasNotice(state))
            {
                display_drawStartupTrace(state, pixels);
            }
        }
    }

    if(state->rotated)
    {
        display_flip(pixels);
    }
}

static int32_t display_sine(int angle)
{
    /* The endpoints include 32768 so quarter turns are exact. */
    static const uint16_t values[] = {
        0, 572, 1144, 1715, 2286, 2856, 3425, 3993, 4560, 5126, 5690, 6252, 6813, 7371, 7927, 8481, 9032, 9580, 10126, 10668, 11207, 11743, 12275, 12803, 13328, 13848, 14365, 14876, 15384, 15886, 16384, 16877, 17364, 17847, 18324, 18795, 19261, 19720, 20174, 20622, 21063, 21498, 21926, 22348, 22763, 23170, 23571, 23965, 24351, 24730, 25102, 25466, 25822, 26170, 26510, 26842, 27166, 27482, 27789, 28088, 28378, 28660, 28932, 29197, 29452, 29698, 29935, 30163, 30382, 30592, 30792, 30983, 31164, 31336, 31499, 31651, 31795, 31928, 32052, 32166, 32270, 32365, 32449, 32524, 32588, 32643, 32688, 32723, 32748, 32763, 32768};
    const int halfTurn = (angle % 180);
    const int index = (halfTurn <= 90) ? halfTurn : (180 - halfTurn);
    const int32_t magnitude = values[index];

    return (angle < 180) ? magnitude : -magnitude;
}

static uint16_t display_interpolate(const uint16_t *source, int32_t sourceX, int32_t sourceY)
{
    const int32_t last = ((DISPLAY_SIDE - 1) * INT32_C(65536));
    uint16_t color = 0U;

    if((sourceX >= 0) && (sourceX <= last) && (sourceY >= 0) && (sourceY <= last))
    {
        const unsigned int column = ((uint32_t)sourceX >> 16U);
        const unsigned int row = ((uint32_t)sourceY >> 16U);
        const unsigned int right = (column < (DISPLAY_SIDE - 1U)) ? 1U : 0U;
        const unsigned int down = (row < (DISPLAY_SIDE - 1U)) ? DISPLAY_SIDE : 0U;
        const uint16_t *sample = &source[(row * DISPLAY_SIDE) + column];
        const uint16_t first = sample[0];

        if((first == sample[right]) && (first == sample[down]) && (first == sample[down + right]))
        {
            color = first;
        }
        else
        {
            const unsigned int horizontal = ((((uint32_t)sourceX & 65535U) + 1024U) >> 11U);
            const unsigned int vertical = ((((uint32_t)sourceY & 65535U) + 1024U) >> 11U);
            const uint16_t top = display_blend(first, sample[right], horizontal);
            const uint16_t bottom = display_blend(sample[down], sample[down + right], horizontal);

            color = display_blend(top, bottom, vertical);
        }
    }

    return color;
}

static void display_rotateOblique(const uint16_t *source, uint16_t *destination, int angle)
{
    /* Walk the inverse transform in 16.16 fixed point about the centre at (119.5, 119.5). */
    const int32_t sine = display_sine(angle);
    const int32_t cosine = display_sine((angle + 90) % 360);
    const int32_t last = (DISPLAY_SIDE - 1);
    int32_t rowX = (last * (32768 - cosine - sine));
    int32_t rowY = (last * (32768 - cosine + sine));

    for(int row = 0; row < DISPLAY_SIDE; ++row)
    {
        int32_t sourceX = rowX;
        int32_t sourceY = rowY;

        for(int column = 0; column < DISPLAY_SIDE; ++column)
        {
            destination[(row * DISPLAY_SIDE) + column] = display_interpolate(source, sourceX, sourceY);
            sourceX += (2 * cosine);
            sourceY -= (2 * sine);
        }

        rowX += (2 * sine);
        rowY += (2 * cosine);
    }
}

void pilot_rotate_panel(const uint16_t *source, uint16_t *destination, int degrees)
{
    int angle = (degrees % 360);

    if(angle < 0)
    {
        angle += 360;
    }

    if(angle == 0)
    {
        for(int offset = 0; offset < DISPLAY_AREA; ++offset)
        {
            destination[offset] = source[offset];
        }
    }
    else if(angle == 180)
    {
        if(source == destination)
        {
            display_flip(destination);
        }
        else
        {
            for(int offset = 0; offset < DISPLAY_AREA; ++offset)
            {
                destination[DISPLAY_AREA - 1 - offset] = source[offset];
            }
        }
    }
    else
    {
        display_rotateOblique(source, destination, angle);
    }
}


static void display_changedTiles(const uint16_t *source, const uint16_t *previous,
                                 int32_t cosine, int32_t sine, uint32_t rows[30],
                                 int left, int top, int right, int bottom)
{
    for(int row = top; row < bottom; ++row)
    {
        for(int column = left; column < right; ++column)
        {
            bool different = false;
            const int first = (row * 8 * DISPLAY_SIDE) + (column * 8);
            for(int y = 0; y < 8 && !different; ++y)
            {
                const int start = first + (y * DISPLAY_SIDE);
                for(int x = start; x < start + 8; ++x)
                {
                    if(source[x] != previous[x])
                    {
                        different = true;
                        break;
                    }
                }
            }
            if(!different)
            {
                continue;
            }

            /* A rotated 8 px tile including bilinear neighbours fits within 7 px of its centre. */
            const int dx = (column * 8 - 116);
            const int dy = (row * 8 - 116);
            const int centerX = 119 * 32768 + 16384 + cosine * dx - sine * dy;
            const int centerY = 119 * 32768 + 16384 + sine * dx + cosine * dy;
            if(centerX < -8 * 32768 || centerX >= 248 * 32768 ||
               centerY < -8 * 32768 || centerY >= 248 * 32768)
            {
                continue;
            }
            const int firstColumn = (centerX + 8 * 32768) / (8 * 32768) - 2;
            const int firstRow = (centerY + 8 * 32768) / (8 * 32768) - 2;
            const uint32_t mask = firstColumn < 0 ? (UINT32_C(7) >> (unsigned int)(-firstColumn)) :
                                  (UINT32_C(7) << (unsigned int)firstColumn);
            for(int index = firstRow; index <= firstRow + 2; ++index)
            {
                if((unsigned int)index < 30U)
                {
                    rows[index] |= mask;
                }
            }
        }
    }
}

static void display_addTileBounds(struct panel_band *band, unsigned tile, struct panel_bounds bounds)
{
    if(band->count != 0U)
    {
        struct panel_bounds *last = &band->windows[band->count - 1U];
        const unsigned lastTile = (last->right - 1U) / PANEL_STRIP_HEIGHT;
        if(tile <= lastTile + PANEL_BRIDGE_TILES + 1U)
        {
            last->right = bounds.right;
            last->top = last->top < bounds.top ? last->top : bounds.top;
            last->bottom = last->bottom > bounds.bottom ? last->bottom : bounds.bottom;
            return;
        }
    }
    band->windows[band->count++] = bounds;
}

static void display_rotateChanges(const uint16_t *source, const uint16_t *previous,
                                  uint16_t *destination, int angle,
                                  int traceLeft, int traceTop, int traceRight, int traceBottom,
                                  struct panel_plan *plan)
{
    uint32_t tiles[30] = {0};
    const int32_t sine = display_sine(angle);
    const int32_t cosine = display_sine((angle + 90) % 360);
    display_changedTiles(source, previous, cosine, sine, tiles,
                         traceLeft / 8, traceTop / 8, traceRight / 8 + 1, traceBottom / 8 + 1);

    const int32_t initialX = 239 * (32768 - cosine - sine);
    const int32_t initialY = 239 * (32768 - cosine + sine);
    for(int ty = 0; ty < 30; ++ty)
    {
        struct panel_band *band = &plan->bands[ty];
        band->count = 0U;
        band->next = 0U;
        for(int tx = 0; tx < 30; ++tx)
        {
            const uint32_t bit = UINT32_C(1) << (unsigned int)tx;
            if((tiles[ty] & bit) == 0U)
            {
                continue;
            }
            unsigned columns = 0U;
            unsigned top = (ty + 1) * 8;
            unsigned bottom = ty * 8;
            for(int row = ty * 8; row < (ty + 1) * 8; ++row)
            {
                unsigned rowChanges = 0U;
                int position = row * DISPLAY_SIDE + tx * 8;
                int32_t x = initialX + row * 2 * sine + tx * 16 * cosine;
                int32_t y = initialY + row * 2 * cosine - tx * 16 * sine;
                for(int column = 0; column < 8; ++column)
                {
                    const uint16_t value = display_interpolate(source, x, y);
                    if(destination[position] != value)
                    {
                        destination[position] = value;
                        rowChanges |= 1U << column;
                    }
                    ++position;
                    x += 2 * cosine;
                    y -= 2 * sine;
                }
                if(rowChanges != 0U)
                {
                    if(columns == 0U)
                    {
                        top = row;
                    }
                    bottom = row + 1;
                    columns |= rowChanges;
                }
            }
            if(columns != 0U)
            {
                display_addTileBounds(band, tx, (struct panel_bounds){
                    .left = tx * 8 + __builtin_ctz(columns),
                    .right = tx * 8 + 32U - __builtin_clz(columns),
                    .top = top, .bottom = bottom,
                });
            }
        }
    }
}

void pilot_rotate_changed(const uint16_t *source, const uint16_t *previous,
                          uint16_t *destination, int degrees, struct panel_plan *plan)
{
    const int angle = ((degrees % 360) + 360) % 360;
    if(previous == NULL)
    {
        pilot_rotate_panel(source, destination, angle);
        for(unsigned int band = 0; band < PANEL_BANDS; ++band)
        {
            plan->bands[band].count = 1U;
            plan->bands[band].next = 0U;
            plan->bands[band].windows[0] = (struct panel_bounds){
                .left = 0U, .right = PANEL_WIDTH, .top = band * PANEL_STRIP_HEIGHT,
                .bottom = (band + 1U) * PANEL_STRIP_HEIGHT,
            };
        }
        return;
    }
    display_rotateChanges(source, previous, destination, angle,
                          0, 0, DISPLAY_SIDE - 1, DISPLAY_SIDE - 1, plan);
}

static void display_markLiveDependency(uint16_t needed[DISPLAY_LIVE_MASK_ROWS], uint32_t entry)
{
    /* Six bits select the first physical block row. Each of three rows then
     * has a four-bit column offset from its band origin and a three-bit mask. */
    const unsigned int top = entry & 63U;
    entry >>= 6U;
    for(unsigned int row = top; row < top + 3U; ++row, entry >>= 7U)
    {
        needed[row] |= (uint16_t)(((entry >> 4U) & 7U) << (entry & 15U));
    }
}

static void display_markLiveChanges(const uint16_t *source, const uint16_t *previous, bool rotated,
                                    uint16_t needed[DISPLAY_LIVE_MASK_ROWS])
{
    int left, top, right, bottom;
    display_traceBounds(rotated, &left, &top, &right, &bottom);
    const unsigned int edge = DISPLAY_LIVE_BLOCK_EDGE;
    const unsigned int start = ((unsigned int)top / edge * DISPLAY_SIDE + (unsigned int)left / edge) * edge;
    const uint32_t *dependency = display_liveDependencies[rotated];
    for(unsigned int row = 0; row < DISPLAY_LIVE_BLOCK_ROWS; ++row)
    {
        unsigned int position = start + row * edge * DISPLAY_SIDE;
        for(unsigned int column = 0; column < DISPLAY_LIVE_BLOCK_COLUMNS; ++column, position += edge, ++dependency)
        {
            unsigned int offset = position;
            for(unsigned int line = 0; line < edge; ++line, offset += DISPLAY_SIDE)
            {
                if(memcmp(source + offset, previous + offset, edge * sizeof(*source)) != 0)
                {
                    display_markLiveDependency(needed, *dependency);
                    break;
                }
            }
        }
    }
}

/* Keep the fixed-geometry work mask off the generic-angle stack. */
static __attribute__((noinline)) void display_rotateLiveChanges(const uint16_t *source, const uint16_t *previous,
                                                               uint16_t *destination, bool rotated, struct panel_plan *plan)
{
    /* Every output block that reads a changed 4 x 4 source block is marked.
     * Unmarked pixels have the same four inputs as the prior rotation. */
    uint16_t needed[DISPLAY_LIVE_MASK_ROWS] = {0};
    display_markLiveChanges(source, previous, rotated, needed);
    const int32_t sine = display_sine(DISPLAY_LIVE_ANGLE);
    const int32_t cosine = display_sine(DISPLAY_LIVE_ANGLE + 90);
    const int32_t initialX = (DISPLAY_SIDE - 1) * (32768 - cosine - sine);
    const int32_t initialY = (DISPLAY_SIDE - 1) * (32768 - cosine + sine);
    const unsigned int edge = DISPLAY_LIVE_BLOCK_EDGE;
    for(unsigned int index = 0; index < PANEL_BANDS; ++index)
    {
        struct panel_band *band = &plan->bands[index];
        band->count = 0U;
        band->next = 0U;
        const unsigned int upper = needed[2U * index];
        const unsigned int lower = needed[2U * index + 1U];
        unsigned int remaining = upper | lower;
        while(remaining != 0U)
        {
            /* Visit the original 8 x 8 tiles in order and trim to changed pixels. */
            const unsigned int pair = (unsigned int)__builtin_ctz(remaining) & ~1U;
            remaining &= ~(3U << pair);
            const unsigned int tileLeft = (display_liveOrigins[rotated][index] + pair) * edge;
            const unsigned int tileTop = index * PANEL_STRIP_HEIGHT;
            const unsigned int halves[] = {(upper >> pair) & 3U, (lower >> pair) & 3U};
            unsigned int columns = 0U, top = tileTop + PANEL_STRIP_HEIGHT, bottom = tileTop;
            for(unsigned int half = 0; half < 2U; ++half)
            {
                if(halves[half] == 0U)
                {
                    continue;
                }
                const unsigned int first = (halves[half] & 1U) != 0U ? 0U : edge;
                const unsigned int end = (halves[half] & 2U) != 0U ? 2U * edge : edge;
                const unsigned int firstRow = tileTop + half * edge;
                for(unsigned int row = firstRow; row < firstRow + edge; ++row)
                {
                    unsigned int rowChanges = 0U;
                    const int32_t columnStart = (int32_t)(tileLeft + first);
                    unsigned int position = row * DISPLAY_SIDE + (unsigned int)columnStart;
                    int32_t x = initialX + (int32_t)row * 2 * sine + columnStart * 2 * cosine;
                    int32_t y = initialY + (int32_t)row * 2 * cosine - columnStart * 2 * sine;
                    for(unsigned int column = first; column < end; ++column)
                    {
                        const uint16_t value = display_interpolate(source, x, y);
                        if(destination[position] != value)
                        {
                            destination[position] = value;
                            rowChanges |= 1U << column;
                        }
                        ++position;
                        x += 2 * cosine;
                        y -= 2 * sine;
                    }
                    if(rowChanges != 0U)
                    {
                        if(columns == 0U)
                        {
                            top = row;
                        }
                        bottom = row + 1U;
                        columns |= rowChanges;
                    }
                }
            }
            if(columns != 0U)
            {
                display_addTileBounds(band, tileLeft / PANEL_STRIP_HEIGHT, (struct panel_bounds){
                    .left = tileLeft + (unsigned int)__builtin_ctz(columns),
                    .right = tileLeft + 32U - (unsigned int)__builtin_clz(columns),
                    .top = top, .bottom = bottom,
                });
            }
        }
    }
}

void pilot_rotate_live_waveform(const uint16_t *source, const uint16_t *previous,
                                uint16_t *destination, int degrees, bool rotated, struct panel_plan *plan)
{
    if(degrees == DISPLAY_LIVE_ANGLE)
    {
        display_rotateLiveChanges(source, previous, destination, rotated, plan);
        return;
    }
    const int angle = ((degrees % 360) + 360) % 360;
    int left, top, right, bottom;
    display_traceBounds(rotated, &left, &top, &right, &bottom);
    display_rotateChanges(source, previous, destination, angle, left, top, right, bottom, plan);
}
