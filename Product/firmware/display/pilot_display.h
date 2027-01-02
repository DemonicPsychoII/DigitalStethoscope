#ifndef PILOT_DISPLAY_H
#define PILOT_DISPLAY_H

#include <stdbool.h>
#include <stdint.h>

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

/** Rotate clockwise about the panel centre. Use distinct 240 x 240 frames except for zero and half turns. */
void pilot_rotate_panel(const uint16_t *source, uint16_t *destination, int degrees);

/** Incrementally update the prior panel from two distinct logical frames at the same angle.
 * Pass NULL as previous after any failed transfer. Bit x of changes[y] marks one 8 x 8 tile. */
void pilot_rotate_changed(const uint16_t *source, const uint16_t *previous,
                          uint16_t *destination, int degrees, uint32_t changes[30]);

#endif
