/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_BPM BPM
 * @{
 * @file
 * Header of the L1_BPM module: the envelope part for the audio thread and the
 * estimate part for the BPM worker; pure C with caller-owned state.
 */

#ifndef L1_BPM_H
#define L1_BPM_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "filter.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define BPM_SAMPLES_PER_ENVELOPE_VALUE 160U                                    /**< P29-ENVELOPE: every 160th value of 16 kHz kept, 100 values per second. */
#define BPM_WINDOW_SIZE                800U                                    /**< P29-WINDOW: envelope values per window, 8 s. */
#define BPM_UPDATE_INTERVAL            100U                                    /**< P29-WINDOW: new envelope values per update, 1 s. */
#define BPM_STORE_SIZE                 (BPM_WINDOW_SIZE + BPM_UPDATE_INTERVAL) /**< P29-WINDOW: window and the slack of one update. */
#define BPM_SHORTEST_CORRELATION_SHIFT 19U                                     /**< P29-SEARCH: neighbour of the 300 BPM shift. */
#define BPM_LONGEST_CORRELATION_SHIFT  201U                                    /**< P29-SEARCH: neighbour of the 30 BPM shift. */
#define BPM_CORRELATION_SIZE           ((BPM_LONGEST_CORRELATION_SHIFT - BPM_SHORTEST_CORRELATION_SHIFT) + 1U)
#define BPM_HISTOGRAM_SIZE             1701U /**< P07: one bin per 0.1 BPM from 30.0 to 200.0 BPM. */
#define BPM_REJECTION_REASON_COUNT     6U    /**< Reasons from BPM_REASON_NO_REPEAT to BPM_REASON_ANALYSIS_LATE. */

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Stage A state of the audio thread. */
struct bpm_envelope
{
    struct filter_envelope lowPass; /**< Two one-pole low-passes at 5 Hz. */
    uint32_t samplesSinceKeptValue; /**< Samples smoothed since the last kept envelope value. */
};

/** Envelope store shared by the audio thread and the BPM worker. */
struct bpm_envelope_store
{
    atomic_uint values[BPM_STORE_SIZE]; /**< Bit patterns of the float envelope values; value n lies at n modulo BPM_STORE_SIZE. */
    atomic_uint startedCount;           /**< Values whose write has started since the session begin. */
};

/** Clipping and silence counts of the microphone samples of one window. */
struct bpm_clipping_and_silence_counts
{
    uint32_t clippedSamples; /**< Samples at the most positive or most negative 24-bit code. */
    uint32_t silentSamples;  /**< Samples of exactly 0. */
};

/** Rejection reasons of a window and of a session. */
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

/** Stage D state kept between the updates of a session. */
struct bpm_hold_rule
{
    uint32_t heldShift;         /**< Held period in envelope values; 0 when none is held. */
    uint32_t disagreementCount; /**< Updates in a row in which the held shift overruled a strong new peak. */
    uint32_t weakUpdateCount;   /**< Updates in a row whose chosen peak was weaker than the strength limit. */
};

/** Stage E collection of one session. */
struct bpm_session_collection
{
    uint32_t acceptedWindowCount;
    uint32_t rejectedWindowCount;                         /**< Skipped windows included. */
    uint32_t rejectionCounts[BPM_REJECTION_REASON_COUNT]; /**< Rejected windows per reason, from BPM_REASON_NO_REPEAT. */
    uint32_t histogram[BPM_HISTOGRAM_SIZE];               /**< Accepted windows per 0.1 BPM from 30.0 BPM. */
    uint64_t coveredSamples;                              /**< Length of the union of the accepted window intervals. */
    uint64_t coveredEndSample;                            /**< First sample after the covered span. */
};

/** Caller-owned state of the BPM worker. */
struct bpm_estimator
{
    float window[BPM_WINDOW_SIZE];           /**< Scratch copy of the window in time order. */
    float correlation[BPM_CORRELATION_SIZE]; /**< Unweighted normalised autocorrelation from BPM_SHORTEST_CORRELATION_SHIFT. */
    struct bpm_hold_rule holdRule;
    struct bpm_session_collection session;
};

/** Decision on one window. */
struct bpm_window_decision
{
    bool accepted;
    float beatsPerMinute;   /**< 0 for a rejected window. */
    float strength;         /**< Unweighted normalised autocorrelation at the chosen peak; 0 before a peak exists. */
    enum bpm_reason reason; /**< BPM_REASON_NONE for an accepted window. */
    uint64_t firstSample;   /**< First microphone sample of the window since the session begin. */
    uint64_t lastSample;    /**< Last microphone sample of the window since the session begin. */
};

/** Result of a finalized session. */
struct bpm_session_result
{
    bool valid;
    float beatsPerMinute;   /**< Median of the accepted windows; 0 for an invalid result. */
    enum bpm_reason reason; /**< Most frequent rejection reason of an invalid result; BPM_REASON_NONE when valid. */
    uint64_t coveredSamples;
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
 * @brief Clear the envelope state and start the store count of a session at 0.
 *
 * @param[out] envelope Stage A state.
 * @param[in,out] store Envelope store.
 */
void bpm_beginEnvelope(struct bpm_envelope *envelope, struct bpm_envelope_store *store);

/**
 * @brief Reduce a block of BPM filter output to envelope values and write them into the store.
 *
 * For each kept value the started count advances, then a release fence orders
 * it before the value is written.
 *
 * @param[in,out] envelope Stage A state.
 * @param[in,out] store Envelope store.
 * @param[in] filteredSamples Output of the BPM filter.
 * @param[in] sampleCount Number of samples.
 *
 * @return Started count after the block.
 */
uint32_t bpm_addFilteredBlock(struct bpm_envelope *envelope, struct bpm_envelope_store *store, const float *filteredSamples, size_t sampleCount);

/**
 * @brief Clear stages C to E for a new session.
 *
 * @param[out] estimator BPM worker state.
 */
void bpm_beginSession(struct bpm_estimator *estimator);

/**
 * @brief Copy the window of an update into the scratch window.
 *
 * @param[in,out] estimator BPM worker state.
 * @param[in] store Envelope store.
 * @param[in] updateCount Count of the update, at least BPM_WINDOW_SIZE.
 *
 * @return False when new values may have overwritten the copied window.
 */
bool bpm_copyWindow(struct bpm_estimator *estimator, const struct bpm_envelope_store *store, uint32_t updateCount);

/**
 * @brief Run stages C and D on the scratch window and collect the decision in stage E.
 *
 * @param[in,out] estimator BPM worker state with a copied window.
 * @param[in] clippingAndSilenceCounts Counts of the microphone samples of the window.
 * @param[in] updateCount Count of the update, at least BPM_WINDOW_SIZE.
 *
 * @return Decision on the window.
 */
struct bpm_window_decision bpm_decideWindow(struct bpm_estimator *estimator, const struct bpm_clipping_and_silence_counts *clippingAndSilenceCounts, uint32_t updateCount);

/**
 * @brief Count windows as rejected with BPM_REASON_ANALYSIS_LATE.
 *
 * @param[in,out] estimator BPM worker state.
 * @param[in] skippedCount Number of skipped windows.
 */
void bpm_addSkippedWindows(struct bpm_estimator *estimator, uint32_t skippedCount);

/**
 * @brief Apply the validity rule of stage E to the collected window decisions.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] sessionLengthSamples Session length in microphone samples.
 *
 * @return Result of the session.
 */
struct bpm_session_result bpm_finalizeSession(const struct bpm_estimator *estimator, uint64_t sessionLengthSamples);

#endif /* L1_BPM_H */

/** @} */
