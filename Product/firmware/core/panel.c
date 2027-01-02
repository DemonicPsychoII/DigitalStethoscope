#include "panel.h"

#include <stddef.h>

_Static_assert(PANEL_WIDTH <= UINT8_MAX, "Panel coordinates must fit in one byte");
_Static_assert(PANEL_TRANSFER_CAPACITY <= 4092U, "SPI transfer exceeds ESP32 limit");

static unsigned payload_length(struct panel_bounds bounds)
{
    return 2U * (unsigned)(bounds.right - bounds.left) * (unsigned)(bounds.bottom - bounds.top);
}

bool panel_encode_window(const uint16_t *current, struct panel_plan *plan,
                         unsigned band, uint8_t *destination, struct panel_slice *slice)
{
    if (!current || !plan || band >= PANEL_BANDS || !destination || !slice) {
        return false;
    }
    struct panel_band *pending = &plan->bands[band];
    if (pending->next == pending->count) {
        return false;
    }
    struct panel_bounds bounds = pending->windows[pending->next++];
    unsigned length = payload_length(bounds);
    /* A merge saves one column/row/write command sequence. Bound the payload by
     * the existing strip buffer and charge any new overdraw against that saving. */
    for (unsigned below = band + 1U; below < PANEL_BANDS && length < PANEL_TRANSFER_CAPACITY; ++below) {
        struct panel_band *next = &plan->bands[below];
        if (next->next == next->count) {
            break;
        }
        struct panel_bounds other = next->windows[next->next];
        struct panel_bounds merged = {
            .left = bounds.left < other.left ? bounds.left : other.left,
            .right = bounds.right > other.right ? bounds.right : other.right,
            .top = bounds.top,
            .bottom = other.bottom,
        };
        unsigned merged_length = payload_length(merged);
        if (merged_length > PANEL_TRANSFER_CAPACITY ||
            merged_length > length + payload_length(other) + PANEL_WINDOW_COMMAND_BYTES) {
            break;
        }
        bounds = merged;
        length = merged_length;
        ++next->next;
    }
    *slice = (struct panel_slice){
        .x = bounds.left, .y = bounds.top, .width = bounds.right - bounds.left,
        .height = bounds.bottom - bounds.top, .length = length,
    };
    for (unsigned line = bounds.top; line < bounds.bottom; ++line) {
        const uint16_t *pixels = current + line * PANEL_WIDTH;
        for (unsigned column = bounds.left; column < bounds.right; ++column) {
            uint16_t pixel = pixels[column];
            *destination++ = (uint8_t)(pixel >> 8U);
            *destination++ = (uint8_t)pixel;
        }
    }
    return true;
}
