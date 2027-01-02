#include "panel.h"

#include <stddef.h>

_Static_assert(PANEL_WIDTH == 240U && PANEL_STRIP_HEIGHT == 8U, "One row of thirty tiles");
_Static_assert(PANEL_TRANSFER_CAPACITY <= 4092U, "SPI transfer exceeds ESP32 limit");

bool panel_encode_strip(const uint16_t *current, uint32_t *changes,
                        unsigned row, uint8_t *destination, struct panel_slice *slice)
{
    if (!current || !changes || row > PANEL_WIDTH - PANEL_STRIP_HEIGHT || !destination || !slice) {
        return false;
    }
    uint32_t pending = *changes & UINT32_C(0x3fffffff);
    if (!pending) {
        return false;
    }
    unsigned first = 0;
    while ((pending & (UINT32_C(1) << first)) == 0) {
        ++first;
    }
    unsigned last = first;
    /* Bridge short gaps. Separate opposite arcs of the ring to avoid sending the entire disk. */
    for (unsigned index = first + 1U; index < 30U && index <= last + 4U; ++index) {
        if (pending & (UINT32_C(1) << index)) {
            last = index;
        }
    }
    *changes = pending & (UINT32_MAX << (last + 1U));
    unsigned left = first * 8U;
    unsigned right = (last + 1U) * 8U;
    *slice = (struct panel_slice){.x = left, .y = row, .width = right - left, .height = PANEL_STRIP_HEIGHT};
    for (unsigned line = row; line < row + PANEL_STRIP_HEIGHT; ++line) {
        for (unsigned column = left; column < right; ++column) {
            uint16_t pixel = current[line * PANEL_WIDTH + column];
            destination[slice->length++] = (uint8_t)(pixel >> 8U);
            destination[slice->length++] = (uint8_t)pixel;
        }
    }
    return true;
}
