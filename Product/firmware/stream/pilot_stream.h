#ifndef PILOT_STREAM_H
#define PILOT_STREAM_H

#include <stdbool.h>
#include <stdint.h>

/**
 * One thread owns the stream operations. Only inhibit may run concurrently.
 * All functions return 0 or a negative errno.
 * The caller enables the I2C bus before initialization and keeps the audio rails powered.
 * A failed start sequence, active transfer or shutdown latches playback off until reboot.
 */

/** Configure both I2S controllers and hold the DAC in hardware reset. */
int pilot_stream_initialize(void);

/** Start muted. Block through headphone soft-start and microphone warm-up. */
int pilot_stream_start(void);

/** Recheck authorization before microphone clocks and during warm-up.
 * A clean withdrawal returns -ECANCELED with reset asserted and both queues idle. */
int pilot_stream_start_guarded(bool (*permitted)(void));

/** Read 4 ms of 16 kHz mono. Each signed 24-bit sample occupies bits 31 through 8. */
int pilot_stream_receive(int32_t mono[64]);

/** After a valid RX read, try to lock the clip source for this block.
 * If lock_clip returns true, leave mono untouched and advance its FIR history.
 * On success with clip_locked true, the caller owns the source lock through source
 * selection. A receive failure releases the lock before shutting down the stream.
 * If lock_clip returns false, it holds no lock and the full mono block is returned. */
int pilot_stream_receive_selected(int32_t mono[64], bool *clip_locked,
                                  bool (*lock_clip)(void), void (*unlock_clip)(void));

/** Queue 4 ms of 16 kHz mono on both outputs. While muted the queued block is silent. */
int pilot_stream_transmit(const int32_t mono[64]);

/** Request digital soft mute or explicitly authorize playback on a running stream. */
int pilot_stream_set_muted(bool muted);

/** Mute, power down, assert reset and release both queues. Safe to repeat. */
int pilot_stream_stop(void);

/** Latch reset until reboot, even before initialization. Repeatable from any thread without I/O waits.
 * A GPIO error leaves the latch set. The audio thread still owns queue cleanup. */
int pilot_stream_inhibit(void);

#endif
