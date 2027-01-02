#ifndef PILOT_DISPLAY_H
#define PILOT_DISPLAY_H

#include <stdbool.h>
#include <stdint.h>

struct panel_plan;

enum pilot_screen
{
    SCREEN_LIVE,
    SCREEN_ACQUIRING,
    SCREEN_RECORD,
    SCREEN_REPLAY,
    SCREEN_DEMO,
    SCREEN_MENU,
    SCREEN_CONNECTED,
    SCREEN_SENDING,
    SCREEN_RECEIVED,
    SCREEN_ERROR,
    SCREEN_WIFI_SETUP,
    SCREEN_OFF,
    SCREEN_SETTINGS,
    SCREEN_VOLUME,
    SCREEN_FILTER,
    SCREEN_HOLD,
    SCREEN_STARTUP
};

/** Times are in ms. The caller supplies percentages in [0, 100] and the oldest waveform sample first. */
struct pilot_display
{
    enum pilot_screen screen;
    unsigned int milliseconds, elapsed, progress, volume, battery, confidence, bpm_tenths, filter, menu, demo;
    bool wifi, connected, charging, rotated;
    const char *notice;
    int8_t waveform[120];
};

/** Draw the complete 240 x 240 host-endian RGB565 frame. rotated adds a half turn. */
void pilot_render(const struct pilot_display *state, uint16_t *pixels);

struct pilot_live_layout
{
    unsigned int battery, confidence, bpm_tenths, filter;
    bool eligible, wifi, connected, charging, finish_prompt, rotated;
};

/** Describe the static parts and orientation of a notice-free Live frame. */
bool pilot_live_layout_matches(const struct pilot_display *state, const struct pilot_live_layout *previous,
                               struct pilot_live_layout *current);

/** Redraw only the waveform in a logical frame with a matching Live layout and orientation. */
void pilot_render_live_waveform(const struct pilot_display *state, uint16_t *pixels);

/** Rotate clockwise about the panel centre. Use distinct 240 x 240 frames except for zero and half turns. */
void pilot_rotate_panel(const uint16_t *source, uint16_t *destination, int degrees);

/** Incrementally update the prior panel from two distinct logical frames at the same angle.
 * Pass NULL as previous after reset or a failed transfer to plan a full refresh. */
void pilot_rotate_changed(const uint16_t *source, const uint16_t *previous,
                          uint16_t *destination, int degrees, struct panel_plan *plan);

/** Update the panel as above when only the Live waveform can differ at the given orientation. */
void pilot_rotate_live_waveform(const uint16_t *source, const uint16_t *previous,
                                uint16_t *destination, int degrees, bool rotated, struct panel_plan *plan);

#endif
