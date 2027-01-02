#include "encoder.h"

int pilot_encoder_sample(struct pilot_encoder *encoder, bool first, bool second)
{
    static const int8_t movement[16] = {0, 1, -1, 0, -1, 0, 0, 1, 1, 0, 0, -1, 0, -1, 1, 0};
    uint8_t sample = 2U * (unsigned)first + (unsigned)second;
    if (!encoder->sampled || ((encoder->last ^ sample) == 3U)) {
        encoder->parts = 0;
    } else {
        encoder->parts += movement[encoder->last * 4U + sample];
    }
    encoder->sampled = true;
    encoder->last = sample;
    if (encoder->parts == 4 || encoder->parts == -4) {
        int step = encoder->parts > 0 ? 1 : -1;
        encoder->parts = 0;
        return step;
    }
    return 0;
}

bool pilot_debounce(struct pilot_contact *contact, int value, uint32_t now, uint32_t stable_ms)
{
    if (!contact->seen || value != contact->candidate) {
        contact->candidate = value;
        contact->since = now;
        contact->seen = true;
    }
    if (now - contact->since < stable_ms ||
        (contact->initialized && contact->value == value)) {
        return false;
    }
    contact->value = value;
    contact->initialized = true;
    return true;
}
