/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * BPM session of the audio thread, signals to the BPM worker, the worker step and its session policy.
 * Private to L2_AUDIO; pure C without RTOS access.
 */

#ifndef L2_AUDIO_BPM_H
#define L2_AUDIO_BPM_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>

#include "audio.h"
#include "bpm.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

/** P05: 15 s at 16 kHz. */
#define AUDIO_MINIMUM_SESSION_SAMPLES (240000U)

/** Update intervals of 1 s in one window of 8 s (P29-WINDOW). */
#define AUDIO_INTERVALS_PER_WINDOW (BPM_WINDOW_SIZE / BPM_UPDATE_INTERVAL)

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Session state of the BPM worker. */
enum audio_bpm_session_state
{
    AUDIO_BPM_SESSION_IDLE,
    AUDIO_BPM_SESSION_COLLECTING,
    AUDIO_BPM_SESSION_MINIMUM_REACHED,
};

/** Signal of the audio thread to the BPM worker. */
enum audio_bpm_signal
{
    AUDIO_BPM_SIGNAL_BEGIN,
    AUDIO_BPM_SIGNAL_UPDATE,
    AUDIO_BPM_SIGNAL_MINIMUM_REACHED,
    AUDIO_BPM_SIGNAL_END,
};

/** Action of the BPM worker on a signal. */
enum audio_bpm_action
{
    AUDIO_BPM_ACTION_IGNORE,
    AUDIO_BPM_ACTION_BEGIN,
    AUDIO_BPM_ACTION_ESTIMATE,
    AUDIO_BPM_ACTION_REPORT_MINIMUM,
    AUDIO_BPM_ACTION_CANCEL,
    AUDIO_BPM_ACTION_FINALIZE,
};

/** Places in which the audio thread publishes signals; only the BPM worker clears a pending bit. */
struct audio_bpm_signals
{
    atomic_uint pendingSignals;          /**< Bits of the begin, the minimum length reached and the end. */
    atomic_uint beginSessionIdentity;    /**< Begin record. */
    atomic_uint updateSequence;          /**< Odd while the audio thread writes the update record. */
    atomic_uint updateCount;             /**< Update record: count of the update. */
    atomic_uint updateClippedSamples;    /**< Update record: clipped samples of the window. */
    atomic_uint updateSilentSamples;     /**< Update record: silent samples of the window. */
    atomic_uint endSessionLengthSamples; /**< End record: session length. */
    atomic_uint endLastUpdateCount;      /**< End record: count of the last update signalled. */
};

/** Session of the audio thread: stage A, the session length and the clipping and silence sums. */
struct audio_bpm_session
{
    bool isActive;                                                                      /**< Between the begin and the end. */
    bool isMinimumSignalled;                                                            /**< The minimum length reached was signalled. */
    uint32_t lengthSamples;                                                             /**< Session length; stays at UINT32_MAX after 74 h. */
    uint32_t envelopeCount;                                                             /**< Started count of the envelope store after the last block. */
    uint32_t lastUpdateCount;                                                           /**< Count of the last update signalled; 0 before the first. */
    struct bpm_envelope envelope;                                                       /**< Stage A state. */
    struct bpm_clipping_and_silence_counts intervalCounts;                              /**< Sums of the update interval in progress. */
    struct bpm_clipping_and_silence_counts intervalHistory[AUDIO_INTERVALS_PER_WINDOW]; /**< Sums of the last completed intervals. */
};

/** BPM worker state. */
struct audio_bpm_worker
{
    enum audio_bpm_session_state state;
    uint32_t sessionIdentity;
    uint32_t lastHandledCount; /**< Count of the last update the worker handled or counted as late. */
    struct bpm_estimator estimator;
};

/** Reports of one worker step to L2_CONTROL, in the order in which they are published. */
struct audio_bpm_reports
{
    bool hasValidityUpdate;
    struct audio_validity_update validityUpdate;
    bool hasMinimumLength;
    uint32_t minimumLengthSessionIdentity;
    bool hasOutcome;
    struct audio_session_outcome outcome;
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
 * @brief Begin a session on the audio thread and publish the begin.
 *
 * Clears stage A, the store count and the sums, writes an update record of count 0 and sets the begin bit.
 * The caller then wakes the worker.
 *
 * @param[out] session Session of the audio thread.
 * @param[in,out] store Envelope store.
 * @param[in,out] signals Signals to the worker.
 * @param[in] sessionIdentity Identity from L2_CONTROL.
 */
void audio_beginBpmSession(struct audio_bpm_session *session, struct bpm_envelope_store *store, struct audio_bpm_signals *signals, uint32_t sessionIdentity);

/**
 * @brief Add one block of a session: stage A, the session length, the sums, and the update and minimum signals.
 *
 * @param[in,out] session Session of the audio thread; nothing happens while it is not active.
 * @param[in,out] store Envelope store.
 * @param[in,out] signals Signals to the worker.
 * @param[in] bpmFilteredSamples Output of the BPM filter for the block.
 * @param[in] blockCounts Clipped and silent samples of the unfiltered block.
 * @param[in] sampleCount Number of samples, at most BPM_SAMPLES_PER_ENVELOPE_VALUE.
 *
 * @return True if a signal was published and the caller must wake the worker.
 */
bool audio_addBpmSessionBlock(struct audio_bpm_session *session,
                              struct bpm_envelope_store *store,
                              struct audio_bpm_signals *signals,
                              const float *bpmFilteredSamples,
                              const struct bpm_clipping_and_silence_counts *blockCounts,
                              uint32_t sampleCount);

/**
 * @brief End the session on the audio thread and publish the end with the session length.
 *
 * @param[in,out] session Session of the audio thread.
 * @param[in,out] signals Signals to the worker.
 *
 * @return True if a session was active and the caller must wake the worker.
 */
bool audio_endBpmSession(struct audio_bpm_session *session, struct audio_bpm_signals *signals);

/**
 * @brief Prepare the worker state at boot: Idle, no session.
 *
 * @param[out] worker BPM worker state.
 */
void audio_initializeBpmWorker(struct audio_bpm_worker *worker);

/**
 * @brief Take the pending signals and handle them in the order begin, update, minimum length reached, end.
 *
 * An end below the minimum length cancels the session without handling the update.
 *
 * @param[in,out] worker BPM worker state.
 * @param[in] store Envelope store.
 * @param[in,out] signals Signals of the audio thread.
 * @param[out] reports Reports to publish to L2_CONTROL.
 */
void audio_runBpmWorkerStep(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports);

/**
 * @brief Session policy of the BPM worker.
 *
 * @param[in] state Current session state.
 * @param[in] signal Signal taken.
 * @param[in] lengthReachesMinimum For AUDIO_BPM_SIGNAL_END, whether the session length reaches the minimum.
 * @param[out] nextState Session state after the action.
 *
 * @return Action of the policy table.
 */
enum audio_bpm_action audio_decideBpmAction(enum audio_bpm_session_state state, enum audio_bpm_signal signal, bool lengthReachesMinimum, enum audio_bpm_session_state *nextState);

#endif /* L2_AUDIO_BPM_H */

/** @} */
