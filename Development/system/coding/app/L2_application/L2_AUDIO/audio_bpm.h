/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Private BPM session, worker signaling, and session policy for L2_AUDIO (pure C).
 */

#ifndef L2_AUDIO_BPM_H
#define L2_AUDIO_BPM_H

#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>

#include "audio.h"
#include "bpm.h"

#define AUDIO_MINIMUM_SESSION_SAMPLES (240000U)                               /**< P05: 15 s at 16 kHz. */
#define AUDIO_INTERVALS_PER_WINDOW    (BPM_WINDOW_SIZE / BPM_UPDATE_INTERVAL) /**< Update intervals per 8 s window. */

enum audio_bpm_session_state
{
    AUDIO_BPM_SESSION_IDLE,
    AUDIO_BPM_SESSION_COLLECTING,
    AUDIO_BPM_SESSION_MINIMUM_REACHED,
};

enum audio_bpm_signal
{
    AUDIO_BPM_SIGNAL_BEGIN,
    AUDIO_BPM_SIGNAL_UPDATE,
    AUDIO_BPM_SIGNAL_MINIMUM_REACHED,
    AUDIO_BPM_SIGNAL_END,
};

enum audio_bpm_action
{
    AUDIO_BPM_ACTION_IGNORE,
    AUDIO_BPM_ACTION_BEGIN,
    AUDIO_BPM_ACTION_ESTIMATE,
    AUDIO_BPM_ACTION_REPORT_MINIMUM,
    AUDIO_BPM_ACTION_CANCEL,
    AUDIO_BPM_ACTION_FINALIZE,
};

struct audio_bpm_signals
{
    atomic_uint pendingSignals;
    atomic_uint beginSessionIdentity;
    atomic_uint updateSequence; /**< Odd while audio thread writes update record. */
    atomic_uint updateCount;
    atomic_uint updateClippedSamples;
    atomic_uint updateSilentSamples;
    atomic_uint endSessionLengthSamples;
    atomic_uint endLastUpdateCount;
};

struct audio_bpm_session
{
    bool isActive;
    bool isMinimumSignalled;
    uint32_t lengthSamples;
    uint32_t envelopeCount;
    uint32_t lastUpdateCount;
    struct bpm_envelope envelope;
    struct bpm_clipping_and_silence_counts intervalCounts;
    struct bpm_clipping_and_silence_counts intervalHistory[AUDIO_INTERVALS_PER_WINDOW];
};

struct audio_bpm_worker
{
    enum audio_bpm_session_state state;
    uint32_t sessionIdentity;
    uint32_t lastHandledCount;
    struct bpm_estimator estimator;
};

struct audio_bpm_reports
{
    bool hasValidityUpdate;
    struct audio_validity_update validityUpdate;
    bool hasMinimumLength;
    uint32_t minimumLengthSessionIdentity;
    bool hasOutcome;
    struct audio_session_outcome outcome;
};

/** Begin a BPM session on the audio thread and publish the begin signal. */
void audio_beginBpmSession(struct audio_bpm_session *session, struct bpm_envelope_store *store, struct audio_bpm_signals *signals, uint32_t sessionIdentity);

/** Feed one filtered block into the active BPM session; returns true if the worker should wake. */
bool audio_addBpmSessionBlock(struct audio_bpm_session *session, struct bpm_envelope_store *store, struct audio_bpm_signals *signals, const float *bpmFilteredSamples, const struct bpm_clipping_and_silence_counts *blockCounts, uint32_t sampleCount);

/** End the active BPM session and publish the end signal; returns true if a session was active. */
bool audio_endBpmSession(struct audio_bpm_session *session, struct audio_bpm_signals *signals);

/** Reset worker state to Idle at boot. */
void audio_initializeBpmWorker(struct audio_bpm_worker *worker);

/** Consume pending signals in order (begin, update, minimum, end) and populate reports. */
void audio_runBpmWorkerStep(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports);

/** Evaluate the BPM worker session policy table for one signal. */
enum audio_bpm_action audio_decideBpmAction(enum audio_bpm_session_state state, enum audio_bpm_signal signal, bool lengthReachesMinimum, enum audio_bpm_session_state *nextState);

#endif /* L2_AUDIO_BPM_H */

/** @} */
