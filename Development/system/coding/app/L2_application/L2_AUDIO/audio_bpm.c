/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Implementation of the L2_AUDIO BPM session, signaling, worker step, and policy.
 */

#include "audio_bpm.h"

#include <string.h>

#define AUDIO_BPM_PENDING_BEGIN             (1U)
#define AUDIO_BPM_PENDING_MINIMUM_REACHED   (2U)
#define AUDIO_BPM_PENDING_END               (4U)
#define AUDIO_BPM_COUNT_BEFORE_FIRST_UPDATE (BPM_WINDOW_SIZE - BPM_UPDATE_INTERVAL)
#define AUDIO_BPM_LONGEST_SESSION_SAMPLES   (0xFFFFFFFFU)

struct audio_bpm_update
{
    uint32_t count;
    struct bpm_clipping_and_silence_counts counts;
};

static void audio_writeUpdateRecord(struct audio_bpm_signals *signals, const struct audio_bpm_update *update)
{
    const unsigned int sequence = atomic_load_explicit(&signals->updateSequence, memory_order_relaxed);

    atomic_store_explicit(&signals->updateSequence, (sequence + 1U), memory_order_relaxed);
    atomic_thread_fence(memory_order_release);

    atomic_store_explicit(&signals->updateCount, update->count, memory_order_relaxed);
    atomic_store_explicit(&signals->updateClippedSamples, update->counts.clippedSamples, memory_order_relaxed);
    atomic_store_explicit(&signals->updateSilentSamples, update->counts.silentSamples, memory_order_relaxed);
    atomic_store_explicit(&signals->updateSequence, (sequence + 2U), memory_order_release);
}

static struct audio_bpm_update audio_readUpdateRecord(struct audio_bpm_signals *signals)
{
    struct audio_bpm_update update = {0};
    unsigned int firstSequence = 0U;
    unsigned int secondSequence = 0U;

    do
    {
        firstSequence = atomic_load_explicit(&signals->updateSequence, memory_order_acquire);
        update.count = atomic_load_explicit(&signals->updateCount, memory_order_relaxed);
        update.counts.clippedSamples = atomic_load_explicit(&signals->updateClippedSamples, memory_order_relaxed);
        update.counts.silentSamples = atomic_load_explicit(&signals->updateSilentSamples, memory_order_relaxed);
        atomic_thread_fence(memory_order_acquire);
        secondSequence = atomic_load_explicit(&signals->updateSequence, memory_order_relaxed);
    } while(((firstSequence & 1U) != 0U) || (firstSequence != secondSequence));

    return update;
}

static bool audio_closeUpdateInterval(struct audio_bpm_session *session, struct audio_bpm_signals *signals)
{
    const uint32_t intervalNumber = (session->envelopeCount / BPM_UPDATE_INTERVAL);

    session->intervalHistory[(intervalNumber - 1U) % AUDIO_INTERVALS_PER_WINDOW] = session->intervalCounts;
    session->intervalCounts.clippedSamples = 0U;
    session->intervalCounts.silentSamples = 0U;

    if(session->envelopeCount < BPM_WINDOW_SIZE)
    {
        return false;
    }

    struct audio_bpm_update update = {.count = (intervalNumber * BPM_UPDATE_INTERVAL)};
    for(uint32_t index = 0U; index < AUDIO_INTERVALS_PER_WINDOW; index++)
    {
        update.counts.clippedSamples += session->intervalHistory[index].clippedSamples;
        update.counts.silentSamples += session->intervalHistory[index].silentSamples;
    }

    session->lastUpdateCount = update.count;
    audio_writeUpdateRecord(signals, &update);
    return true;
}

static void audio_handleUpdate(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports)
{
    const struct audio_bpm_update update = audio_readUpdateRecord(signals);
    if(update.count <= worker->lastHandledCount)
    {
        return;
    }

    enum audio_bpm_session_state nextState = worker->state;
    const enum audio_bpm_action action = audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_UPDATE, false, &nextState);

    if(action == AUDIO_BPM_ACTION_ESTIMATE)
    {
        const uint32_t replacedCount = (((update.count - worker->lastHandledCount) / BPM_UPDATE_INTERVAL) - 1U);
        bpm_addSkippedWindows(&worker->estimator, replacedCount);

        reports->hasValidityUpdate = true;
        reports->validityUpdate.sessionIdentity = worker->sessionIdentity;

        if(bpm_copyWindow(&worker->estimator, store, update.count))
        {
            const struct bpm_window_decision decision = bpm_decideWindow(&worker->estimator, &update.counts, update.count);

            reports->validityUpdate.accepted = decision.accepted;
            reports->validityUpdate.beatsPerMinute = decision.beatsPerMinute;
            reports->validityUpdate.reason = decision.reason;
        }
        else
        {
            bpm_addSkippedWindows(&worker->estimator, 1U);
            reports->validityUpdate.reason = BPM_REASON_ANALYSIS_LATE;
        }
    }

    worker->lastHandledCount = update.count;
    worker->state = nextState;
}

static void audio_handleEnd(struct audio_bpm_worker *worker, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports)
{
    const uint32_t sessionLengthSamples = atomic_load_explicit(&signals->endSessionLengthSamples, memory_order_relaxed);
    const uint32_t lastSignalledCount = atomic_load_explicit(&signals->endLastUpdateCount, memory_order_relaxed);
    enum audio_bpm_session_state nextState = worker->state;
    const enum audio_bpm_action action = audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_END, (sessionLengthSamples >= AUDIO_MINIMUM_SESSION_SAMPLES), &nextState);

    worker->state = nextState;

    if(action == AUDIO_BPM_ACTION_FINALIZE)
    {
        if(lastSignalledCount > worker->lastHandledCount)
        {
            bpm_addSkippedWindows(&worker->estimator, ((lastSignalledCount - worker->lastHandledCount) / BPM_UPDATE_INTERVAL));
            worker->lastHandledCount = lastSignalledCount;
        }

        const struct bpm_session_result result = bpm_finalizeSession(&worker->estimator, sessionLengthSamples);

        reports->outcome.kind = result.valid ? AUDIO_SESSION_OUTCOME_VALID : AUDIO_SESSION_OUTCOME_INVALID;
        reports->outcome.beatsPerMinute = result.beatsPerMinute;
        reports->outcome.reason = result.reason;
        reports->outcome.coveredSamples = result.coveredSamples;
    }
    else if(action == AUDIO_BPM_ACTION_CANCEL)
    {
        worker->lastHandledCount = audio_readUpdateRecord(signals).count;
        reports->outcome.kind = AUDIO_SESSION_OUTCOME_CANCELLED;
    }
    else
    {
        return;
    }

    reports->hasOutcome = true;
    reports->outcome.sessionIdentity = worker->sessionIdentity;
    reports->outcome.sessionLengthSamples = sessionLengthSamples;
}

void audio_beginBpmSession(struct audio_bpm_session *session, struct bpm_envelope_store *store, struct audio_bpm_signals *signals, uint32_t sessionIdentity)
{
    const struct audio_bpm_update emptyUpdate = {0};

    (void)memset(session, 0, sizeof(*session));
    bpm_beginEnvelope(&session->envelope, store);
    session->isActive = true;

    audio_writeUpdateRecord(signals, &emptyUpdate);
    atomic_store_explicit(&signals->beginSessionIdentity, sessionIdentity, memory_order_relaxed);
    (void)atomic_fetch_or_explicit(&signals->pendingSignals, AUDIO_BPM_PENDING_BEGIN, memory_order_release);
}

bool audio_addBpmSessionBlock(struct audio_bpm_session *session, struct bpm_envelope_store *store, struct audio_bpm_signals *signals, const float *bpmFilteredSamples, const struct bpm_clipping_and_silence_counts *blockCounts, uint32_t sampleCount)
{
    if(!session->isActive)
    {
        return false;
    }

    const uint32_t previousCount = session->envelopeCount;
    const uint32_t remainingLength = (AUDIO_BPM_LONGEST_SESSION_SAMPLES - session->lengthSamples);

    session->envelopeCount = bpm_addFilteredBlock(&session->envelope, store, bpmFilteredSamples, sampleCount);
    session->lengthSamples += ((sampleCount < remainingLength) ? sampleCount : remainingLength);
    session->intervalCounts.clippedSamples += blockCounts->clippedSamples;
    session->intervalCounts.silentSamples += blockCounts->silentSamples;

    bool isSignalled = false;
    if((session->envelopeCount / BPM_UPDATE_INTERVAL) != (previousCount / BPM_UPDATE_INTERVAL))
    {
        isSignalled = audio_closeUpdateInterval(session, signals);
    }

    if((session->lengthSamples >= AUDIO_MINIMUM_SESSION_SAMPLES) && !session->isMinimumSignalled)
    {
        session->isMinimumSignalled = true;
        (void)atomic_fetch_or_explicit(&signals->pendingSignals, AUDIO_BPM_PENDING_MINIMUM_REACHED, memory_order_release);
        isSignalled = true;
    }

    return isSignalled;
}

bool audio_endBpmSession(struct audio_bpm_session *session, struct audio_bpm_signals *signals)
{
    if(!session->isActive)
    {
        return false;
    }

    session->isActive = false;
    atomic_store_explicit(&signals->endSessionLengthSamples, session->lengthSamples, memory_order_relaxed);
    atomic_store_explicit(&signals->endLastUpdateCount, session->lastUpdateCount, memory_order_relaxed);
    (void)atomic_fetch_or_explicit(&signals->pendingSignals, AUDIO_BPM_PENDING_END, memory_order_release);
    return true;
}

void audio_initializeBpmWorker(struct audio_bpm_worker *worker)
{
    (void)memset(worker, 0, sizeof(*worker));
}

void audio_runBpmWorkerStep(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports)
{
    const unsigned int pendingSignals = atomic_exchange_explicit(&signals->pendingSignals, 0U, memory_order_acq_rel);

    (void)memset(reports, 0, sizeof(*reports));

    if((pendingSignals & AUDIO_BPM_PENDING_BEGIN) != 0U)
    {
        bpm_beginSession(&worker->estimator);
        worker->sessionIdentity = atomic_load_explicit(&signals->beginSessionIdentity, memory_order_relaxed);
        worker->lastHandledCount = AUDIO_BPM_COUNT_BEFORE_FIRST_UPDATE;
        worker->state = AUDIO_BPM_SESSION_COLLECTING;
    }

    const bool isEndPending = ((pendingSignals & AUDIO_BPM_PENDING_END) != 0U);
    const bool isEndBelowMinimum = (isEndPending && (atomic_load_explicit(&signals->endSessionLengthSamples, memory_order_relaxed) < AUDIO_MINIMUM_SESSION_SAMPLES));

    /* A session ending below the minimum length is cancelled without analysing its pending update. */
    if(!isEndBelowMinimum)
    {
        audio_handleUpdate(worker, store, signals, reports);
    }

    if((pendingSignals & AUDIO_BPM_PENDING_MINIMUM_REACHED) != 0U)
    {
        enum audio_bpm_session_state nextState = worker->state;
        if(audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_MINIMUM_REACHED, false, &nextState) == AUDIO_BPM_ACTION_REPORT_MINIMUM)
        {
            reports->hasMinimumLength = true;
            reports->minimumLengthSessionIdentity = worker->sessionIdentity;
        }
        worker->state = nextState;
    }

    if(isEndPending)
    {
        audio_handleEnd(worker, signals, reports);
    }
}

enum audio_bpm_action audio_decideBpmAction(enum audio_bpm_session_state state, enum audio_bpm_signal signal, bool lengthReachesMinimum, enum audio_bpm_session_state *nextState)
{
    *nextState = state;

    if(signal == AUDIO_BPM_SIGNAL_BEGIN)
    {
        *nextState = AUDIO_BPM_SESSION_COLLECTING;
        return AUDIO_BPM_ACTION_BEGIN;
    }

    if((state != AUDIO_BPM_SESSION_COLLECTING) && (state != AUDIO_BPM_SESSION_MINIMUM_REACHED))
    {
        return AUDIO_BPM_ACTION_IGNORE;
    }

    if(signal == AUDIO_BPM_SIGNAL_UPDATE)
    {
        return AUDIO_BPM_ACTION_ESTIMATE;
    }

    if(signal == AUDIO_BPM_SIGNAL_MINIMUM_REACHED)
    {
        if(state == AUDIO_BPM_SESSION_COLLECTING)
        {
            *nextState = AUDIO_BPM_SESSION_MINIMUM_REACHED;
            return AUDIO_BPM_ACTION_REPORT_MINIMUM;
        }
        return AUDIO_BPM_ACTION_IGNORE;
    }

    *nextState = AUDIO_BPM_SESSION_IDLE;
    return lengthReachesMinimum ? AUDIO_BPM_ACTION_FINALIZE : AUDIO_BPM_ACTION_CANCEL;
}

/** @} */
