/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L2_AUDIO AUDIO
 * @{
 * @file
 * L2 audio path driven by L2_CONTROL commands.
 */

#ifndef L2_AUDIO_H
#define L2_AUDIO_H

#include <stdbool.h>
#include <stdint.h>

#include "bpm.h"
#include "feedback.h"

enum audio_command
{
    AUDIO_COMMAND_START, /**< Start both links, the block loop, and a session; ignored while running or faulted. */
    AUDIO_COMMAND_STOP,  /**< End the session, leave the block loop, and stop both links; ignored while stopped. */
};

enum audio_listening_path
{
    AUDIO_LISTENING_PATH_RAW,
    AUDIO_LISTENING_PATH_MURMUR,
    AUDIO_LISTENING_PATH_BPM,
};

struct audio_validity_update
{
    uint32_t sessionIdentity;
    bool accepted;
    float beatsPerMinute;
    enum bpm_reason reason;
};

enum audio_session_outcome_kind
{
    AUDIO_SESSION_OUTCOME_CANCELLED, /**< Shorter than P05 minimum length. */
    AUDIO_SESSION_OUTCOME_VALID,
    AUDIO_SESSION_OUTCOME_INVALID,
};

struct audio_session_outcome
{
    uint32_t sessionIdentity;
    enum audio_session_outcome_kind kind;
    float beatsPerMinute;
    enum bpm_reason reason;
    uint32_t sessionLengthSamples;
    uint64_t coveredSamples;
};

enum audio_event
{
    AUDIO_EVENT_STARTED,
    AUDIO_EVENT_STOPPED,
    AUDIO_EVENT_FAULT, /**< Link failed; no further stream starts until restart. */
};

/** Non-blocking callback invoked on the audio thread for stream lifecycle events. */
typedef void (*audio_event_handler)(enum audio_event event, enum feedback_code fault);

/** Non-blocking callback invoked on the BPM worker for per-window validity updates. */
typedef void (*audio_validity_update_handler)(const struct audio_validity_update *update);

/** Non-blocking callback invoked on the BPM worker after populating a minimum-length or outcome slot. */
typedef void (*audio_report_signal_handler)(void);

struct audio_handlers
{
    audio_event_handler event;
    audio_validity_update_handler validityUpdate;
    audio_report_signal_handler reportSignal;
};

/** Initialize both I2S links and start the audio and BPM worker threads; returns FEEDBACK_NONE or failed link code. */
enum feedback_code audio_init(const struct audio_handlers *handlers);

/** Enqueue a command for the audio thread without waiting; returns 0 or -ENOMSG if full. */
int audio_postCommand(enum audio_command command, uint32_t sessionIdentity);

/** Select the listening path without waiting; crossfades over 20 ms (P09) from the next block. */
void audio_setListeningPath(enum audio_listening_path path);

/** Take the pending minimum-length report out of its slot; returns true if present. */
bool audio_takeMinimumLengthReport(uint32_t *sessionIdentity);

/** Take the pending session outcome out of its slot; returns true if present. */
bool audio_takeSessionOutcome(struct audio_session_outcome *outcome);

/** Set output volume (0-100%, clamped) without waiting; applies from the next block. */
void audio_setVolume(uint8_t volumePercent);

#endif /* L2_AUDIO_H */

/** @} */
