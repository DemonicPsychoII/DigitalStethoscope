#ifndef PILOT_CODEC_H
#define PILOT_CODEC_H

#include <stdbool.h>

/** Queue a zero block and wait for space if the transmit pool is full. */
typedef int (*pilot_codec_supply_silence)(void);

int pilot_codec_initialize(void);
int pilot_codec_inhibit(void);
int pilot_codec_checkInhibit(void);
int pilot_codec_assertReset(void);
int pilot_codec_prepare(void);
int pilot_codec_powerUp(pilot_codec_supply_silence supplySilence);
int pilot_codec_setMuted(bool muted);
int pilot_codec_supervise(bool muted);
int pilot_codec_powerDown(pilot_codec_supply_silence supplySilence);

#endif
