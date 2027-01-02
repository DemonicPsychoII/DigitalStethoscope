#ifndef PILOT_MICROPHONE_H
#define PILOT_MICROPHONE_H

#include <stdint.h>

/** Clear the delay line and working samples at start and shutdown. */
void pilot_microphone_reset(void);

/** Filter the first slot of 128 stereo I2S frames and return 64 left-aligned mono samples. */
void pilot_microphone_decimate(const int32_t stereo[256], int32_t mono[64]);

/** Retain the same FIR history as a decimated block when its mono output is unused. */
void pilot_microphone_advance_history(const int32_t stereo[256]);

#endif
