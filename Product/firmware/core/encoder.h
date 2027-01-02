#ifndef PILOT_ENCODER_H
#define PILOT_ENCODER_H

#include <stdbool.h>
#include <stdint.h>

struct pilot_encoder {
    uint8_t last;
    int8_t parts;
    bool sampled;
};

struct pilot_contact {
    int value;
    int candidate;
    uint32_t since;
    bool initialized;
    bool seen;
};

int pilot_encoder_sample(struct pilot_encoder *encoder, bool first, bool second);
bool pilot_debounce(struct pilot_contact *contact, int value, uint32_t now, uint32_t stable_ms);
#endif
