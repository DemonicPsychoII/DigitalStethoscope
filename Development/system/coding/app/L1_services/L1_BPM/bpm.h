/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_BPM BPM
 * @{
 * @file
 * Envelope extraction (audio thread) and BPM estimation (BPM worker) with caller-owned state.
 */

#ifndef L1_BPM_H
#define L1_BPM_H

#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "filter.h"

#define BPM_SAMPLES_PER_ENVELOPE_VALUE 160U                                    /**< P29-ENVELOPE: 100 Hz envelope from 16 kHz audio. */
#define BPM_WINDOW_SIZE                800U                                    /**< P29-WINDOW: 8 s window. */
#define BPM_UPDATE_INTERVAL            100U                                    /**< P29-WINDOW: 1 s update interval. */
#define BPM_STORE_SIZE                 (BPM_WINDOW_SIZE + BPM_UPDATE_INTERVAL) /**< Window plus one update interval of slack. */
#define BPM_SHORTEST_CORRELATION_SHIFT 19U                                     /**< Neighbour of the 300 BPM shift. */
#define BPM_LONGEST_CORRELATION_SHIFT  201U                                    /**< Neighbour of the 30 BPM shift. */
#define BPM_CORRELATION_SIZE           ((BPM_LONGEST_CORRELATION_SHIFT - BPM_SHORTEST_CORRELATION_SHIFT) + 1U)
#define BPM_HISTOGRAM_SIZE             1701U /**< P07: 0.1 BPM bins from 30.0 to 200.0 BPM. */
#define BPM_REJECTION_REASON_COUNT     6U    /**< BPM_REASON_NO_REPEAT through BPM_REASON_ANALYSIS_LATE. */

struct bpm_envelope
{
    struct filter_envelope lowPass;
    uint32_t samplesSinceKeptValue;
};

struct bpm_envelope_store
{
    atomic_uint values[BPM_STORE_SIZE]; /**< Float bit patterns indexed by n % BPM_STORE_SIZE. */
    atomic_uint startedCount;           /**< Values whose write has started since session begin. */
};

struct bpm_clipping_and_silence_counts
{
    uint32_t clippedSamples;
    uint32_t silentSamples;
};

enum bpm_reason
{
    BPM_REASON_NONE,
    BPM_REASON_NO_REPEAT,
    BPM_REASON_OUTSIDE_RANGE,
    BPM_REASON_CLIPPING,
    BPM_REASON_NO_MICROPHONE_SIGNAL,
    BPM_REASON_WEAK_REPEAT,
    BPM_REASON_ANALYSIS_LATE
};

struct bpm_hold_rule
{
    uint32_t heldShift; /**< Held period in envelope values; 0 when none. */
    uint32_t disagreementCount;
    uint32_t weakUpdateCount;
};

struct bpm_session_collection
{
    uint32_t acceptedWindowCount;
    uint32_t rejectedWindowCount;
    uint32_t rejectionCounts[BPM_REJECTION_REASON_COUNT];
    uint32_t histogram[BPM_HISTOGRAM_SIZE];
    uint64_t coveredSamples;
    uint64_t coveredEndSample;
};

struct bpm_estimator
{
    float window[BPM_WINDOW_SIZE];
    float correlation[BPM_CORRELATION_SIZE];
    struct bpm_hold_rule holdRule;
    struct bpm_session_collection session;
};

struct bpm_window_decision
{
    bool accepted;
    float beatsPerMinute;
    float strength;
    enum bpm_reason reason;
    uint64_t firstSample;
    uint64_t lastSample;
};

struct bpm_session_result
{
    bool valid;
    float beatsPerMinute;
    enum bpm_reason reason;
    uint64_t coveredSamples;
};

/** Clear stage A envelope state and reset store startedCount to 0. */
void bpm_beginEnvelope(struct bpm_envelope *envelope, struct bpm_envelope_store *store);

/** Rectify, smooth, decimate, and write envelope values into the store; returns new startedCount. */
uint32_t bpm_addFilteredBlock(struct bpm_envelope *envelope, struct bpm_envelope_store *store, const float *filteredSamples, size_t sampleCount);

/** Clear stages C to E for a new session. */
void bpm_beginSession(struct bpm_estimator *estimator);

/** Copy the window ending at updateCount into estimator->window; returns false if overwritten. */
bool bpm_copyWindow(struct bpm_estimator *estimator, const struct bpm_envelope_store *store, uint32_t updateCount);

/** Run stages C and D on the copied window and collect the decision in stage E. */
struct bpm_window_decision bpm_decideWindow(struct bpm_estimator *estimator, const struct bpm_clipping_and_silence_counts *clippingAndSilenceCounts, uint32_t updateCount);

/** Count skipped windows as rejected with BPM_REASON_ANALYSIS_LATE. */
void bpm_addSkippedWindows(struct bpm_estimator *estimator, uint32_t skippedCount);

/** Apply stage E session validity rules to the collected window decisions. */
struct bpm_session_result bpm_finalizeSession(const struct bpm_estimator *estimator, uint64_t sessionLengthSamples);

#endif /* L1_BPM_H */

/** @} */
