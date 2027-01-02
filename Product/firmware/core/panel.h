#ifndef PILOT_PANEL_H
#define PILOT_PANEL_H

#include <stdbool.h>
#include <stdint.h>

#define PANEL_WIDTH 240U
#define PANEL_PIXELS (PANEL_WIDTH * PANEL_WIDTH)
#define PANEL_STRIP_HEIGHT 8U
#define PANEL_TRANSFER_CAPACITY (PANEL_WIDTH * PANEL_STRIP_HEIGHT * 2U)

struct panel_slice {
    uint16_t x;
    uint16_t y;
    uint16_t width;
    uint16_t height;
    uint32_t length;
};

/** Consume one run of dirty tiles from the mask. Call until false for each eight-row strip. */
bool panel_encode_strip(const uint16_t *current, uint32_t *changes,
                        unsigned row, uint8_t *destination, struct panel_slice *slice);
#endif
