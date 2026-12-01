/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Implementation of the BPM session of the audio thread, the signals to the BPM worker,
 * the worker step and its session policy.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "audio_bpm.h"

#include <string.h>

#ifdef CONFIG_THREAD_ANALYZER
#include <zephyr/kernel.h>
uint32_t audio_CopyStartCycle;
uint32_t audio_CopyEndCycle;
#endif

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define AUDIO_BPM_PENDING_BEGIN           (1U) /**< Pending bit of the session begin. */
#define AUDIO_BPM_PENDING_MINIMUM_REACHED (2U) /**< Pending bit of the minimum length reached. */
#define AUDIO_BPM_PENDING_END             (4U) /**< Pending bit of the session end. */

/** Last handled count at a begin: the count before the first update, so the first update counts no late one. */
#define AUDIO_BPM_COUNT_BEFORE_FIRST_UPDATE (BPM_WINDOW_SIZE - BPM_UPDATE_INTERVAL)

#define AUDIO_BPM_LONGEST_SESSION_SAMPLES (0xFFFFFFFFU) /**< The session length stops here instead of wrapping. */

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Copy of the update record. */
struct audio_bpm_update
{
    uint32_t count;
    struct bpm_clipping_and_silence_counts counts;
};

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL VARIABLES                                                     */
/***********************************************************************/

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

/**
 * @brief Write the update record under its sequence number.
 *
 * @param[in,out] signals Signals to the worker.
 * @param[in] update Count and window counts of the update.
 */
static void audio_writeUpdateRecord(struct audio_bpm_signals *signals, const struct audio_bpm_update *update);

/**
 * @brief Read the update record; repeat while the audio thread writes it.
 *
 * @param[in] signals Signals of the audio thread.
 *
 * @return Consistent copy of the record.
 */
static struct audio_bpm_update audio_readUpdateRecord(struct audio_bpm_signals *signals);

/**
 * @brief Close the update interval: keep its sums and, from the first full window on, publish an update.
 *
 * @param[in,out] session Session of the audio thread.
 * @param[in,out] signals Signals to the worker.
 *
 * @return True if an update was published.
 */
static bool audio_closeUpdateInterval(struct audio_bpm_session *session, struct audio_bpm_signals *signals);

/**
 * @brief Handle the newest update record if it lies beyond the last handled count.
 *
 * @param[in,out] worker BPM worker state.
 * @param[in] store Envelope store.
 * @param[in,out] signals Signals of the audio thread.
 * @param[out] reports Receives the validity update.
 */
static void audio_handleUpdate(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports);

/**
 * @brief Handle the session end: finalize or cancel by the session length.
 *
 * @param[in,out] worker BPM worker state.
 * @param[in,out] signals Signals of the audio thread.
 * @param[out] reports Receives the outcome.
 */
static void audio_handleEnd(struct audio_bpm_worker *worker, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports);

/**
 * @brief Number of updates between two update counts, the later one included.
 *
 * @param[in] laterCount Later update count.
 * @param[in] earlierCount Earlier update count.
 *
 * @return 0 when laterCount does not lie beyond earlierCount.
 */
static uint32_t audio_countUpdatesBetween(uint32_t laterCount, uint32_t earlierCount);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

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

bool audio_addBpmSessionBlock(struct audio_bpm_session *session,
                              struct bpm_envelope_store *store,
                              struct audio_bpm_signals *signals,
                              const float *bpmFilteredSamples,
                              const struct bpm_clipping_and_silence_counts *blockCounts,
                              uint32_t sampleCount)
{
    bool isSignalled = false;

    if(session->isActive)
    {
        const uint32_t previousCount = session->envelopeCount;
        const uint32_t remainingLength = (AUDIO_BPM_LONGEST_SESSION_SAMPLES - session->lengthSamples);

        session->envelopeCount = bpm_addFilteredBlock(&session->envelope, store, bpmFilteredSamples, sampleCount);
        session->lengthSamples += ((sampleCount < remainingLength) ? sampleCount : remainingLength);
        session->intervalCounts.clippedSamples += blockCounts->clippedSamples;
        session->intervalCounts.silentSamples += blockCounts->silentSamples;

        const bool isIntervalComplete = ((session->envelopeCount / BPM_UPDATE_INTERVAL) != (previousCount / BPM_UPDATE_INTERVAL));
        const bool isMinimumReached = (session->lengthSamples >= AUDIO_MINIMUM_SESSION_SAMPLES);

        if(isIntervalComplete)
        {
            isSignalled = audio_closeUpdateInterval(session, signals);
        }

        if(isMinimumReached && !session->isMinimumSignalled)
        {
            session->isMinimumSignalled = true;
            (void)atomic_fetch_or_explicit(&signals->pendingSignals, AUDIO_BPM_PENDING_MINIMUM_REACHED, memory_order_release);
            isSignalled = true;
        }
    }

    return isSignalled;
}

bool audio_endBpmSession(struct audio_bpm_session *session, struct audio_bpm_signals *signals)
{
    const bool wasActive = session->isActive;

    if(wasActive)
    {
        session->isActive = false;

        atomic_store_explicit(&signals->endSessionLengthSamples, session->lengthSamples, memory_order_relaxed);
        atomic_store_explicit(&signals->endLastUpdateCount, session->lastUpdateCount, memory_order_relaxed);
        (void)atomic_fetch_or_explicit(&signals->pendingSignals, AUDIO_BPM_PENDING_END, memory_order_release);
    }

    return wasActive;
}

void audio_initializeBpmWorker(struct audio_bpm_worker *worker)
{
    worker->state = AUDIO_BPM_SESSION_IDLE;
    worker->sessionIdentity = 0U;
    worker->lastHandledCount = 0U;
    bpm_beginSession(&worker->estimator);
}

void audio_runBpmWorkerStep(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports)
{
    const unsigned int pendingSignals = atomic_exchange_explicit(&signals->pendingSignals, 0U, memory_order_acq_rel);
    enum audio_bpm_session_state nextState = worker->state;

    (void)memset(reports, 0, sizeof(*reports));

    if((pendingSignals & AUDIO_BPM_PENDING_BEGIN) != 0U)
    {
        const enum audio_bpm_action action = audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_BEGIN, false, &nextState);

        if(action == AUDIO_BPM_ACTION_BEGIN)
        {
            bpm_beginSession(&worker->estimator);
            worker->sessionIdentity = atomic_load_explicit(&signals->beginSessionIdentity, memory_order_relaxed);
            worker->lastHandledCount = AUDIO_BPM_COUNT_BEFORE_FIRST_UPDATE;
        }

        worker->state = nextState;
    }

    const bool isEndPending = ((pendingSignals & AUDIO_BPM_PENDING_END) != 0U);
    const bool isEndBelowMinimum = (isEndPending && (atomic_load_explicit(&signals->endSessionLengthSamples, memory_order_relaxed) < AUDIO_MINIMUM_SESSION_SAMPLES));

    /* A session that ends below the minimum length is cancelled; the cancel takes over its pending update unanalysed. */
    if(!isEndBelowMinimum)
    {
        audio_handleUpdate(worker, store, signals, reports);
    }

    if((pendingSignals & AUDIO_BPM_PENDING_MINIMUM_REACHED) != 0U)
    {
        const enum audio_bpm_action action = audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_MINIMUM_REACHED, false, &nextState);

        if(action == AUDIO_BPM_ACTION_REPORT_MINIMUM)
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
    enum audio_bpm_action action = AUDIO_BPM_ACTION_IGNORE;
    const bool isInSession = ((state == AUDIO_BPM_SESSION_COLLECTING) || (state == AUDIO_BPM_SESSION_MINIMUM_REACHED));

    *nextState = state;

    if(signal == AUDIO_BPM_SIGNAL_BEGIN)
    {
        action = AUDIO_BPM_ACTION_BEGIN;
        *nextState = AUDIO_BPM_SESSION_COLLECTING;
    }
    else if(!isInSession)
    {
        /* Idle ignores everything but a begin. */
    }
    else if(signal == AUDIO_BPM_SIGNAL_UPDATE)
    {
        action = AUDIO_BPM_ACTION_ESTIMATE;
    }
    else if(signal == AUDIO_BPM_SIGNAL_MINIMUM_REACHED)
    {
        if(state == AUDIO_BPM_SESSION_COLLECTING)
        {
            action = AUDIO_BPM_ACTION_REPORT_MINIMUM;
            *nextState = AUDIO_BPM_SESSION_MINIMUM_REACHED;
        }
    }
    else if(lengthReachesMinimum)
    {
        action = AUDIO_BPM_ACTION_FINALIZE;
        *nextState = AUDIO_BPM_SESSION_IDLE;
    }
    else
    {
        /* The audio thread signals the minimum from the same length, so a shorter end only follows Collecting. */
        action = AUDIO_BPM_ACTION_CANCEL;
        *nextState = AUDIO_BPM_SESSION_IDLE;
    }

    return action;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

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
    const bool isWindowFull = (session->envelopeCount >= BPM_WINDOW_SIZE);
    struct audio_bpm_update update = {0};

    session->intervalHistory[(intervalNumber - 1U) % AUDIO_INTERVALS_PER_WINDOW] = session->intervalCounts;
    session->intervalCounts.clippedSamples = 0U;
    session->intervalCounts.silentSamples = 0U;

    if(isWindowFull)
    {
        update.count = (intervalNumber * BPM_UPDATE_INTERVAL);

        for(uint32_t index = 0U; index < AUDIO_INTERVALS_PER_WINDOW; index++)
        {
            update.counts.clippedSamples += session->intervalHistory[index].clippedSamples;
            update.counts.silentSamples += session->intervalHistory[index].silentSamples;
        }

        session->lastUpdateCount = update.count;
        audio_writeUpdateRecord(signals, &update);
    }

    return isWindowFull;
}

static void audio_handleUpdate(struct audio_bpm_worker *worker, const struct bpm_envelope_store *store, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports)
{
    const struct audio_bpm_update update = audio_readUpdateRecord(signals);
    const bool isNewUpdate = (update.count > worker->lastHandledCount);
    enum audio_bpm_session_state nextState = worker->state;

    if(isNewUpdate)
    {
        const enum audio_bpm_action action = audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_UPDATE, false, &nextState);

        if(action == AUDIO_BPM_ACTION_ESTIMATE)
        {
            const uint32_t replacedCount = (audio_countUpdatesBetween(update.count, worker->lastHandledCount) - 1U);

            bpm_addSkippedWindows(&worker->estimator, replacedCount);

#ifdef CONFIG_THREAD_ANALYZER
            audio_CopyStartCycle = k_cycle_get_32();
#endif
            const bool isWindowIntact = bpm_copyWindow(&worker->estimator, store, update.count);
#ifdef CONFIG_THREAD_ANALYZER
            audio_CopyEndCycle = k_cycle_get_32();
#endif

            reports->hasValidityUpdate = true;
            reports->validityUpdate.sessionIdentity = worker->sessionIdentity;

            if(isWindowIntact)
            {
                const struct bpm_window_decision decision = bpm_decideWindow(&worker->estimator, &update.counts, update.count);

                reports->validityUpdate.accepted = decision.accepted;
                reports->validityUpdate.beatsPerMinute = decision.beatsPerMinute;
                reports->validityUpdate.reason = decision.reason;
            }
            else
            {
                bpm_addSkippedWindows(&worker->estimator, 1U);
                reports->validityUpdate.accepted = false;
                reports->validityUpdate.beatsPerMinute = 0.0f;
                reports->validityUpdate.reason = BPM_REASON_ANALYSIS_LATE;
            }
        }

        worker->lastHandledCount = update.count;
        worker->state = nextState;
    }
}

static void audio_handleEnd(struct audio_bpm_worker *worker, struct audio_bpm_signals *signals, struct audio_bpm_reports *reports)
{
    const uint32_t sessionLengthSamples = atomic_load_explicit(&signals->endSessionLengthSamples, memory_order_relaxed);
    const uint32_t lastSignalledCount = atomic_load_explicit(&signals->endLastUpdateCount, memory_order_relaxed);
    const bool lengthReachesMinimum = (sessionLengthSamples >= AUDIO_MINIMUM_SESSION_SAMPLES);
    enum audio_bpm_session_state nextState = worker->state;
    const enum audio_bpm_action action = audio_decideBpmAction(worker->state, AUDIO_BPM_SIGNAL_END, lengthReachesMinimum, &nextState);

    if(action == AUDIO_BPM_ACTION_FINALIZE)
    {
        bpm_addSkippedWindows(&worker->estimator, audio_countUpdatesBetween(lastSignalledCount, worker->lastHandledCount));

        if(lastSignalledCount > worker->lastHandledCount)
        {
            worker->lastHandledCount = lastSignalledCount;
        }

        const struct bpm_session_result result = bpm_finalizeSession(&worker->estimator, sessionLengthSamples);

        reports->outcome.kind = (result.valid ? AUDIO_SESSION_OUTCOME_VALID : AUDIO_SESSION_OUTCOME_INVALID);
        reports->outcome.beatsPerMinute = result.beatsPerMinute;
        reports->outcome.reason = result.reason;
        reports->outcome.coveredSamples = result.coveredSamples;
    }
    else if(action == AUDIO_BPM_ACTION_CANCEL)
    {
        const struct audio_bpm_update update = audio_readUpdateRecord(signals);

        worker->lastHandledCount = update.count;
        reports->outcome.kind = AUDIO_SESSION_OUTCOME_CANCELLED;
        reports->outcome.beatsPerMinute = 0.0f;
        reports->outcome.reason = BPM_REASON_NONE;
        reports->outcome.coveredSamples = 0U;
    }
    else
    {
        /* No session to end. */
    }

    if((action == AUDIO_BPM_ACTION_FINALIZE) || (action == AUDIO_BPM_ACTION_CANCEL))
    {
        reports->hasOutcome = true;
        reports->outcome.sessionIdentity = worker->sessionIdentity;
        reports->outcome.sessionLengthSamples = sessionLengthSamples;
    }

    worker->state = nextState;
}

static uint32_t audio_countUpdatesBetween(uint32_t laterCount, uint32_t earlierCount)
{
    const bool isLater = (laterCount > earlierCount);

    return (isLater ? ((laterCount - earlierCount) / BPM_UPDATE_INTERVAL) : 0U);
}

/** @} */
