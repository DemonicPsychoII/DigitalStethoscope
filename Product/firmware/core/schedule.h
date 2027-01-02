#ifndef PILOT_SCHEDULE_H
#define PILOT_SCHEDULE_H

#include "pilot.h"

enum radio_state {
    RADIO_UNUSED,
    RADIO_ACTIVE,
    RADIO_PAUSING,
    RADIO_PAUSED
};

enum pilot_operation {
    OPERATION_NONE,
    OPERATION_START_AUDIO,
    OPERATION_STOP_AUDIO,
    OPERATION_PAUSE_RADIO,
    OPERATION_RESUME_RADIO,
    OPERATION_SETUP,
    OPERATION_SUBMIT
};

struct pilot_schedule {
    enum radio_state radio;
    struct pilot_action delivery;
    uint32_t radio_since;
    uint32_t submitted_id;
    bool setup_requested;
};

bool pilot_needs_audio(const struct pilot_device *device);

/** Advance one nonblocking step. The audio owner confirms stop after removing queued blocks. */
enum pilot_operation pilot_next_operation(struct pilot_device *device,
    struct pilot_schedule *schedule, bool audio_active, bool radio_stopped);
#endif
