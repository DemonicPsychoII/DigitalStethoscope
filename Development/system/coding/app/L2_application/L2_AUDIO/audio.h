/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L2_AUDIO AUDIO
 * @{
 * @file
 * L2 audio path, driven by control commands.
 * Implements Development/system/design/AUDIO/interfaces-and-behavior.md.
 */

#ifndef L2_AUDIO_H
#define L2_AUDIO_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdbool.h>
#include <stdint.h>

#include "bpm.h"
#include "feedback.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Command from L2_CONTROL to the audio thread. */
enum audio_command
{
    AUDIO_COMMAND_START, /**< Start both links, the block loop and a session; ignored while running and after a fault. */
    AUDIO_COMMAND_STOP,  /**< End the session, leave the block loop and stop both links; ignored while stopped. */
};

/** Listening path that the Raw/Murmur/BPM switch selects (P08). */
enum audio_listening_path
{
    AUDIO_LISTENING_PATH_RAW,    /**< No band filter. */
    AUDIO_LISTENING_PATH_MURMUR, /**< Murmur filter. */
    AUDIO_LISTENING_PATH_BPM,    /**< BPM filter, the same instance that feeds the analysis. */
};

/** Decision on one analysis window, tagged with its session. */
struct audio_validity_update
{
    uint32_t sessionIdentity;
    bool accepted;
    float beatsPerMinute;   /**< 0 for a rejected window. */
    enum bpm_reason reason; /**< BPM_REASON_NONE for an accepted window. */
};

/** How a session ended. */
enum audio_session_outcome_kind
{
    AUDIO_SESSION_OUTCOME_CANCELLED, /**< Shorter than the minimum length (P05); no result. */
    AUDIO_SESSION_OUTCOME_VALID,     /**< Valid result with a BPM value. */
    AUDIO_SESSION_OUTCOME_INVALID,   /**< Invalid result with a reason and no BPM value. */
};

/** Outcome of a session, tagged with its session. */
struct audio_session_outcome
{
    uint32_t sessionIdentity;
    enum audio_session_outcome_kind kind;
    float beatsPerMinute;          /**< Median of the accepted windows for a valid result, otherwise 0. */
    enum bpm_reason reason;        /**< Most frequent rejection reason for an invalid result, otherwise BPM_REASON_NONE. */
    uint32_t sessionLengthSamples; /**< The result covers microphone samples 0 to sessionLengthSamples - 1 of the session. */
    uint64_t coveredSamples;       /**< Length of the union of the accepted window intervals. */
};

/** Report from the audio thread to L2_CONTROL. */
enum audio_event
{
    AUDIO_EVENT_STARTED, /**< Both links run and the block loop has started. */
    AUDIO_EVENT_STOPPED, /**< Stopped after AUDIO_COMMAND_STOP; output silent. */
    AUDIO_EVENT_FAULT,   /**< A link failed; both links are dropped and the thread starts no stream until the device restarts. */
};

/**
 * @brief Receives reports on the audio thread.
 *
 * Must not block.
 *
 * @param[in] event Report from the audio thread.
 * @param[in] fault FEEDBACK_MICROPHONE_FAILURE or FEEDBACK_AUDIO_OUTPUT_FAILURE for AUDIO_EVENT_FAULT, otherwise FEEDBACK_NONE.
 */
typedef void (*audio_event_handler)(enum audio_event event, enum feedback_code fault);

/**
 * @brief Receives a validity update on the BPM worker.
 *
 * Must not block; may drop the update.
 *
 * @param[in] update Decision on one analysis window.
 */
typedef void (*audio_validity_update_handler)(const struct audio_validity_update *update);

/**
 * @brief Raises the control signal on the BPM worker after a minimum-length report or an outcome is in its slot.
 *
 * Must not block and must not fail.
 */
typedef void (*audio_report_signal_handler)(void);

/** Receivers of the reports of L2_AUDIO; set once at boot. */
struct audio_handlers
{
    audio_event_handler event;                    /**< Reports of the audio thread. */
    audio_validity_update_handler validityUpdate; /**< Validity updates of the BPM worker. */
    audio_report_signal_handler reportSignal;     /**< Minimum length or outcome waits in its slot. */
};

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTION PROTOTYPES                                          */
/***********************************************************************/

/**
 * @brief Initialize both I2S links and start the audio thread and the BPM worker, which wait.
 *
 * No stream runs afterwards. Call once at boot.
 *
 * @param[in] handlers Receivers of the reports; no member may be NULL.
 *
 * @return FEEDBACK_NONE, or the catalogue code of the link that failed.
 */
enum feedback_code audio_init(const struct audio_handlers *handlers);

/**
 * @brief Send a command to the audio thread without waiting.
 *
 * Only L2_CONTROL sends commands.
 *
 * @param[in] command Command to send.
 * @param[in] sessionIdentity Identity of the session that AUDIO_COMMAND_START begins; ignored for AUDIO_COMMAND_STOP.
 *
 * @return 0 on success, -ENOMSG if the command queue is full.
 */
int audio_postCommand(enum audio_command command, uint32_t sessionIdentity);

/**
 * @brief Select the listening path without waiting.
 *
 * A change fades over 20 ms from the next block on (P09). The path is Raw until the first call.
 *
 * @param[in] path Listening path of the switch position.
 */
void audio_setListeningPath(enum audio_listening_path path);

/**
 * @brief Take the minimum-length report out of its slot.
 *
 * @param[out] sessionIdentity Session that reached the minimum length.
 *
 * @return True if the slot held a report.
 */
bool audio_takeMinimumLengthReport(uint32_t *sessionIdentity);

/**
 * @brief Take the session outcome out of its slot.
 *
 * @param[out] outcome Outcome of the session.
 *
 * @return True if the slot held an outcome.
 */
bool audio_takeSessionOutcome(struct audio_session_outcome *outcome);

/**
 * @brief Set the volume of the audio output without waiting.
 *
 * Applies from the next block. The volume is 0 % until the first call.
 *
 * @param[in] volumePercent Volume, 0 to 100; higher values count as 100.
 */
void audio_setVolume(uint8_t volumePercent);

#endif /* L2_AUDIO_H */

/** @} */
