#ifndef PILOT_PANEL_H
#define PILOT_PANEL_H

#include <stdbool.h>
#include <stdint.h>

#define PANEL_WIDTH 240U
#define PANEL_PIXELS (PANEL_WIDTH * PANEL_WIDTH)
#define PANEL_STRIP_HEIGHT 8U
#define PANEL_BANDS (PANEL_WIDTH / PANEL_STRIP_HEIGHT)
#define PANEL_TILES_PER_BAND PANEL_BANDS
#define PANEL_BRIDGE_TILES 3U
#define PANEL_WINDOWS_PER_BAND ((PANEL_TILES_PER_BAND + PANEL_BRIDGE_TILES + 1U) / (PANEL_BRIDGE_TILES + 2U))
#define PANEL_TRANSFER_CAPACITY (PANEL_WIDTH * PANEL_STRIP_HEIGHT * 2U)
#define PANEL_WINDOW_COMMAND_BYTES 11U

struct panel_bounds {
    uint8_t left, right, top, bottom;
};

struct panel_band {
    struct panel_bounds windows[PANEL_WINDOWS_PER_BAND];
    uint8_t count, next;
};

struct panel_plan {
    struct panel_band bands[PANEL_BANDS];
};

struct panel_slice {
    uint16_t x;
    uint16_t y;
    uint16_t width;
    uint16_t height;
    uint32_t length;
};

/** Consume and encode one RGB565 window. Visit each band in order and call until false. */
bool panel_encode_window(const uint16_t *current, struct panel_plan *plan,
                         unsigned band, uint8_t *destination, struct panel_slice *slice);
#endif
