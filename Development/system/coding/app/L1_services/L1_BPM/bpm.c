/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_BPM
 * @{
 * @file
 * Implementation of the L1_BPM envelope part (stages A and B) and estimate
 * part (stages C to E).
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "bpm.h"

#include <math.h>
#include <string.h>

#ifdef CONFIG_THREAD_ANALYZER
#include <zephyr/kernel.h>
uint32_t bpm_StageCycles[5];
#define BPM_STAGE_MARK(index) (bpm_StageCycles[(index)] = k_cycle_get_32())
#else
#define BPM_STAGE_MARK(index) ((void)0)
#endif

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define BPM_SMOOTHING_CHUNK_SIZE          64U /**< Samples rectified and smoothed per pass; bounds the stack use. */
#define BPM_MICROPHONE_SAMPLES_PER_WINDOW (BPM_WINDOW_SIZE * BPM_SAMPLES_PER_ENVELOPE_VALUE)
#define BPM_SAMPLE_LIMIT_PERCENT          1U   /**< P29-DECISION: clipped and silent samples each at most 1 % of the window. */
#define BPM_SHORTEST_PERIOD_SHIFT         30U  /**< P29-SEARCH: 200 BPM. */
#define BPM_SHORTEST_CANDIDATE_SHIFT      20U  /**< P29-SEARCH: 300 BPM, shortest faster-rate candidate. */
#define BPM_LONGEST_PERIOD_SHIFT          200U /**< P29-SEARCH: 30 BPM. */
#define BPM_ENVELOPE_VALUES_PER_MINUTE    6000U
#define BPM_LOWEST_BEATS_PER_MINUTE       30.0f
#define BPM_HIGHEST_BEATS_PER_MINUTE      200.0f
#define BPM_STRENGTH_LIMIT                0.4f /**< P29-DECISION: weakest accepted repeat. */
#define BPM_FASTER_RATE_DIVISOR_COUNT     3U
#define BPM_FASTER_RATE_TOLERANCE_PERCENT 10U
#define BPM_FASTER_RATE_FRACTION          0.6f
#define BPM_FASTER_RATE_STRICT_FRACTION   0.95f
#define BPM_FASTER_RATE_STRICT_FROM_BPM   70U
#define BPM_HOLD_TOLERANCE_PERCENT        15U
#define BPM_HOLD_RIVAL_FRACTION           0.2f
#define BPM_HOLD_UPDATE_LIMIT             10U
#define BPM_REFINEMENT_OFFSET_LIMIT       0.5f
#define BPM_HISTOGRAM_BINS_PER_BPM        10.0f
#define BPM_VALID_COVERAGE_PERCENT        80U
#define BPM_NO_SHIFT                      0U
#define BPM_PERCENT                       100U

#ifndef BPM_AFTER_WINDOW_VALUE_COPY
/** Runs after each value that bpm_copyWindow copies; without an earlier definition it does nothing. */
#define BPM_AFTER_WINDOW_VALUE_COPY(value) ((void)(value))
#endif

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

_Static_assert(sizeof(float) == sizeof(unsigned int), "an envelope value holds the bit pattern of a float");

static const uint32_t bpm_FasterRateDivisors[BPM_FASTER_RATE_DIVISOR_COUNT] = {4U, 3U, 2U};

/** Order in which equal rejection counts decide the reason of an invalid session. */
static const enum bpm_reason bpm_ReasonPriority[BPM_REJECTION_REASON_COUNT] = {
    BPM_REASON_CLIPPING,
    BPM_REASON_NO_MICROPHONE_SIGNAL,
    BPM_REASON_NO_REPEAT,
    BPM_REASON_OUTSIDE_RANGE,
    BPM_REASON_WEAK_REPEAT,
    BPM_REASON_ANALYSIS_LATE,
};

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
 * @brief Write one envelope value with the started count advanced before it.
 *
 * @param[in,out] store Envelope store.
 * @param[in] valueIndex Index of the value since the session begin.
 * @param[in] value Envelope value.
 */
static void bpm_writeEnvelopeValue(struct bpm_envelope_store *store, uint32_t valueIndex, float value);

/**
 * @brief Replace each value with log(1 + value / mean) and remove the mean of the result.
 *
 * @param[in,out] window Scratch window.
 *
 * @return False when the window mean is 0 or all values are equal after the logarithm.
 */
static bool bpm_applyLogStep(float *window);

/**
 * @brief Compute the normalised autocorrelation of the window for every shift.
 *
 * @param[in,out] estimator BPM worker state with the window after the log step.
 */
static void bpm_correlateWindow(struct bpm_estimator *estimator);

/**
 * @brief Run stage D on the correlation.
 *
 * @param[in,out] estimator BPM worker state with the correlation.
 * @param[in,out] decision Decision that receives the rate, the strength or the reason.
 */
static void bpm_decidePeriod(struct bpm_estimator *estimator, struct bpm_window_decision *decision);

/**
 * @brief Unweighted correlation at a shift.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] shift Shift from BPM_SHORTEST_CORRELATION_SHIFT to BPM_LONGEST_CORRELATION_SHIFT.
 *
 * @return Normalised autocorrelation.
 */
static float bpm_getCorrelation(const struct bpm_estimator *estimator, uint32_t shift);

/**
 * @brief Correlation at a shift, weighted by the share of the window that overlaps.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] shift Shift from BPM_SHORTEST_CORRELATION_SHIFT to BPM_LONGEST_CORRELATION_SHIFT.
 *
 * @return Weighted correlation.
 */
static float bpm_getWeightedCorrelation(const struct bpm_estimator *estimator, uint32_t shift);

/**
 * @brief Tell whether the weighted correlation has a peak at a shift.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] shift Shift from BPM_SHORTEST_CANDIDATE_SHIFT to BPM_LONGEST_PERIOD_SHIFT.
 *
 * @return True when higher than at the shift before and at least as high as at the shift after.
 */
static bool bpm_isPeak(const struct bpm_estimator *estimator, uint32_t shift);

/**
 * @brief Tell whether a shift is a peak higher than the highest peak found so far.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] shift Shift from BPM_SHORTEST_CANDIDATE_SHIFT to BPM_LONGEST_PERIOD_SHIFT.
 * @param[in] highestShift Highest peak found so far, or BPM_NO_SHIFT.
 *
 * @return True for a peak when no peak was found or when it is higher than highestShift.
 */
static bool bpm_isHigherPeak(const struct bpm_estimator *estimator, uint32_t shift, uint32_t highestShift);

/**
 * @brief Find the highest peak whose shift times a divisor lies near a reference shift.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] referenceShift Shift to compare with.
 * @param[in] divisor Divisor of the reference shift.
 * @param[in] tolerancePercent Allowed distance from referenceShift / divisor, in percent of it.
 * @param[in] shortestShift Shortest shift searched: BPM_SHORTEST_CANDIDATE_SHIFT or BPM_SHORTEST_PERIOD_SHIFT.
 *
 * @return Shift of the peak, or BPM_NO_SHIFT when no peak lies in the range.
 */
static uint32_t bpm_findHighestPeakNear(const struct bpm_estimator *estimator, uint32_t referenceShift, uint32_t divisor, uint32_t tolerancePercent, uint32_t shortestShift);

/**
 * @brief Apply the faster-rate check to the highest peak.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] highestShift Shift of the highest peak.
 *
 * @return Shift of the first candidate that reaches the fraction, otherwise highestShift.
 */
static uint32_t bpm_checkFasterRate(const struct bpm_estimator *estimator, uint32_t highestShift);

/**
 * @brief Apply the hold rule to the new shift and update the held shift.
 *
 * @param[in,out] estimator BPM worker state.
 * @param[in] newShift Shift after the faster-rate check.
 * @param[in] highestShift Shift of the highest peak.
 *
 * @return Chosen shift.
 */
static uint32_t bpm_applyHoldRule(struct bpm_estimator *estimator, uint32_t newShift, uint32_t highestShift);

/**
 * @brief Place the period between shifts with a parabola through the unweighted correlation.
 *
 * @param[in] estimator BPM worker state.
 * @param[in] shift Chosen shift.
 *
 * @return Period in envelope values, within BPM_REFINEMENT_OFFSET_LIMIT of shift.
 */
static float bpm_refinePeriod(const struct bpm_estimator *estimator, uint32_t shift);

/**
 * @brief Add one window decision to the stage E collection.
 *
 * @param[in,out] session Stage E collection.
 * @param[in] decision Window decision.
 */
static void bpm_collectDecision(struct bpm_session_collection *session, const struct bpm_window_decision *decision);

/**
 * @brief Count rejected windows for a reason.
 *
 * @param[in,out] session Stage E collection.
 * @param[in] reason Rejection reason other than BPM_REASON_NONE.
 * @param[in] windowCount Number of windows.
 */
static void bpm_countRejections(struct bpm_session_collection *session, enum bpm_reason reason, uint32_t windowCount);

/**
 * @brief Find the histogram bin of an accepted window in ascending order.
 *
 * @param[in] session Stage E collection.
 * @param[in] position Position from 0 to acceptedWindowCount - 1.
 *
 * @return Bin index.
 */
static uint32_t bpm_findHistogramBin(const struct bpm_session_collection *session, uint32_t position);

/**
 * @brief Find the most frequent rejection reason.
 *
 * @param[in] session Stage E collection.
 *
 * @return Reason, the earlier one in bpm_ReasonPriority on equal counts; BPM_REASON_NONE without rejections.
 */
static enum bpm_reason bpm_findMostFrequentReason(const struct bpm_session_collection *session);

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

void bpm_beginEnvelope(struct bpm_envelope *envelope, struct bpm_envelope_store *store)
{
    filter_clearEnvelope(&envelope->lowPass);
    envelope->samplesSinceKeptValue = 0U;
    atomic_store_explicit(&store->startedCount, 0U, memory_order_relaxed);
}

uint32_t bpm_addFilteredBlock(struct bpm_envelope *envelope, struct bpm_envelope_store *store, const float *filteredSamples, size_t sampleCount)
{
    uint32_t startedCount = (uint32_t)atomic_load_explicit(&store->startedCount, memory_order_relaxed);
    size_t processedCount = 0U;

    while(processedCount < sampleCount)
    {
        float smoothed[BPM_SMOOTHING_CHUNK_SIZE];
        const size_t remainingCount = (sampleCount - processedCount);
        const size_t chunkSize = (remainingCount < BPM_SMOOTHING_CHUNK_SIZE) ? remainingCount : BPM_SMOOTHING_CHUNK_SIZE;

        for(size_t sample = 0U; sample < chunkSize; sample++)
        {
            smoothed[sample] = fabsf(filteredSamples[processedCount + sample]);
        }

        filter_smoothEnvelope(&envelope->lowPass, smoothed, smoothed, chunkSize);

        for(size_t sample = 0U; sample < chunkSize; sample++)
        {
            envelope->samplesSinceKeptValue++;

            if(envelope->samplesSinceKeptValue == BPM_SAMPLES_PER_ENVELOPE_VALUE)
            {
                envelope->samplesSinceKeptValue = 0U;
                bpm_writeEnvelopeValue(store, startedCount, smoothed[sample]);
                startedCount++;
            }
        }

        processedCount += chunkSize;
    }

    return startedCount;
}

void bpm_beginSession(struct bpm_estimator *estimator)
{
    (void)memset(estimator, 0, sizeof(*estimator));
}

bool bpm_copyWindow(struct bpm_estimator *estimator, const struct bpm_envelope_store *store, uint32_t updateCount)
{
    const uint32_t firstValueIndex = (updateCount - BPM_WINDOW_SIZE);

    for(uint32_t value = 0U; value < BPM_WINDOW_SIZE; value++)
    {
        const uint32_t position = ((firstValueIndex + value) % BPM_STORE_SIZE);
        const unsigned int bits = atomic_load_explicit(&store->values[position], memory_order_relaxed);

        (void)memcpy(&estimator->window[value], &bits, sizeof(estimator->window[value]));
        BPM_AFTER_WINDOW_VALUE_COPY(value);
    }

    atomic_thread_fence(memory_order_acquire);

    const uint32_t startedCount = (uint32_t)atomic_load_explicit(&store->startedCount, memory_order_relaxed);
    const uint32_t valuesBeyondUpdate = (startedCount - updateCount);

    return (valuesBeyondUpdate <= BPM_UPDATE_INTERVAL);
}

struct bpm_window_decision bpm_decideWindow(struct bpm_estimator *estimator, const struct bpm_clipping_and_silence_counts *clippingAndSilenceCounts, uint32_t updateCount)
{
    const uint32_t sampleLimit = ((BPM_MICROPHONE_SAMPLES_PER_WINDOW * BPM_SAMPLE_LIMIT_PERCENT) / BPM_PERCENT);
    const uint64_t firstSample = ((uint64_t)(updateCount - BPM_WINDOW_SIZE) * BPM_SAMPLES_PER_ENVELOPE_VALUE);
    struct bpm_window_decision decision = {
        .accepted = false,
        .beatsPerMinute = 0.0f,
        .strength = 0.0f,
        .reason = BPM_REASON_NONE,
        .firstSample = firstSample,
        .lastSample = ((firstSample + BPM_MICROPHONE_SAMPLES_PER_WINDOW) - 1U),
    };

    if(clippingAndSilenceCounts->clippedSamples > sampleLimit)
    {
        decision.reason = BPM_REASON_CLIPPING;
    }
    else if(clippingAndSilenceCounts->silentSamples > sampleLimit)
    {
        decision.reason = BPM_REASON_NO_MICROPHONE_SIGNAL;
    }
    else
    {
        BPM_STAGE_MARK(0);
        const bool hasPattern = bpm_applyLogStep(estimator->window);
        BPM_STAGE_MARK(1);

        if(hasPattern)
        {
            bpm_correlateWindow(estimator);
            BPM_STAGE_MARK(2);
            bpm_decidePeriod(estimator, &decision);
            BPM_STAGE_MARK(3);
        }
        else
        {
            decision.reason = BPM_REASON_NO_REPEAT;
        }
    }

    bpm_collectDecision(&estimator->session, &decision);
    BPM_STAGE_MARK(4);

    return decision;
}

void bpm_addSkippedWindows(struct bpm_estimator *estimator, uint32_t skippedCount)
{
    bpm_countRejections(&estimator->session, BPM_REASON_ANALYSIS_LATE, skippedCount);
}

struct bpm_session_result bpm_finalizeSession(const struct bpm_estimator *estimator, uint64_t sessionLengthSamples)
{
    const struct bpm_session_collection *session = &estimator->session;
    const uint64_t acceptedCount = session->acceptedWindowCount;
    const uint64_t decisionCount = (acceptedCount + session->rejectedWindowCount);
    const bool isShareReached = (acceptedCount > 0U) && ((acceptedCount * 2U) >= decisionCount);
    const bool isCoverageReached = ((session->coveredSamples * BPM_PERCENT) >= (sessionLengthSamples * BPM_VALID_COVERAGE_PERCENT));
    struct bpm_session_result result = {
        .valid = false,
        .beatsPerMinute = 0.0f,
        .reason = BPM_REASON_NONE,
        .coveredSamples = session->coveredSamples,
    };

    if(isShareReached && isCoverageReached)
    {
        const uint32_t upperPosition = (session->acceptedWindowCount / 2U);
        const bool isCountEven = ((session->acceptedWindowCount % 2U) == 0U);
        const uint32_t lowerPosition = isCountEven ? (upperPosition - 1U) : upperPosition;
        const uint32_t lowerBin = bpm_findHistogramBin(session, lowerPosition);
        const uint32_t upperBin = bpm_findHistogramBin(session, upperPosition);
        const float medianBin = ((float)(lowerBin + upperBin) / 2.0f);

        result.valid = true;
        result.beatsPerMinute = (BPM_LOWEST_BEATS_PER_MINUTE + (medianBin / BPM_HISTOGRAM_BINS_PER_BPM));
    }
    else
    {
        result.reason = bpm_findMostFrequentReason(session);
    }

    return result;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static void bpm_writeEnvelopeValue(struct bpm_envelope_store *store, uint32_t valueIndex, float value)
{
    const uint32_t position = (valueIndex % BPM_STORE_SIZE);
    unsigned int bits = 0U;

    (void)memcpy(&bits, &value, sizeof(bits));
    atomic_store_explicit(&store->startedCount, valueIndex + 1U, memory_order_relaxed);
    atomic_thread_fence(memory_order_release);
    atomic_store_explicit(&store->values[position], bits, memory_order_relaxed);
}

static bool bpm_applyLogStep(float *window)
{
    float sum = 0.0f;
    bool hasPattern = false;

    for(uint32_t value = 0U; value < BPM_WINDOW_SIZE; value++)
    {
        sum += window[value];
    }

    const float mean = (sum / (float)BPM_WINDOW_SIZE);

    if(mean > 0.0f)
    {
        float logarithmSum = 0.0f;

        for(uint32_t value = 0U; value < BPM_WINDOW_SIZE; value++)
        {
            window[value] = logf(1.0f + (window[value] / mean));
            logarithmSum += window[value];
            hasPattern = (hasPattern || (window[value] != window[0]));
        }

        const float logarithmMean = (logarithmSum / (float)BPM_WINDOW_SIZE);

        for(uint32_t value = 0U; value < BPM_WINDOW_SIZE; value++)
        {
            window[value] -= logarithmMean;
        }
    }

    return hasPattern;
}

static void bpm_correlateWindow(struct bpm_estimator *estimator)
{
    const float *window = estimator->window;
    const uint32_t longestOverlap = (BPM_WINDOW_SIZE - BPM_LONGEST_CORRELATION_SHIFT);
    float firstPartEnergy = 0.0f;
    float secondPartEnergy = 0.0f;

    for(uint32_t value = 0U; value < longestOverlap; value++)
    {
        firstPartEnergy += (window[value] * window[value]);
        secondPartEnergy += (window[value + BPM_LONGEST_CORRELATION_SHIFT] * window[value + BPM_LONGEST_CORRELATION_SHIFT]);
    }

    for(uint32_t shift = BPM_LONGEST_CORRELATION_SHIFT; shift >= BPM_SHORTEST_CORRELATION_SHIFT; shift--)
    {
        const uint32_t overlap = (BPM_WINDOW_SIZE - shift);
        float product = 0.0f;
        float correlation = 0.0f;

        if(shift < BPM_LONGEST_CORRELATION_SHIFT)
        {
            firstPartEnergy += (window[overlap - 1U] * window[overlap - 1U]);
            secondPartEnergy += (window[shift] * window[shift]);
        }

        for(uint32_t value = 0U; value < overlap; value++)
        {
            product += (window[value] * window[value + shift]);
        }

        if((firstPartEnergy > 0.0f) && (secondPartEnergy > 0.0f))
        {
            correlation = (product / sqrtf(firstPartEnergy * secondPartEnergy));
        }

        estimator->correlation[shift - BPM_SHORTEST_CORRELATION_SHIFT] = correlation;
    }
}

static void bpm_decidePeriod(struct bpm_estimator *estimator, struct bpm_window_decision *decision)
{
    uint32_t highestShift = BPM_NO_SHIFT;

    for(uint32_t shift = BPM_SHORTEST_PERIOD_SHIFT; shift <= BPM_LONGEST_PERIOD_SHIFT; shift++)
    {
        const bool isHigherPeak = bpm_isHigherPeak(estimator, shift, highestShift);

        if(isHigherPeak)
        {
            highestShift = shift;
        }
    }

    if(highestShift == BPM_NO_SHIFT)
    {
        decision->reason = BPM_REASON_NO_REPEAT;
    }
    else
    {
        const uint32_t newShift = bpm_checkFasterRate(estimator, highestShift);
        const uint32_t chosenShift = bpm_applyHoldRule(estimator, newShift, highestShift);
        const float period = bpm_refinePeriod(estimator, chosenShift);
        const float unroundedBeatsPerMinute = ((float)BPM_ENVELOPE_VALUES_PER_MINUTE / period);
        const float beatsPerMinute = (roundf(unroundedBeatsPerMinute * BPM_HISTOGRAM_BINS_PER_BPM) / BPM_HISTOGRAM_BINS_PER_BPM);

        decision->strength = bpm_getCorrelation(estimator, chosenShift);

        if((beatsPerMinute < BPM_LOWEST_BEATS_PER_MINUTE) || (beatsPerMinute > BPM_HIGHEST_BEATS_PER_MINUTE))
        {
            decision->reason = BPM_REASON_OUTSIDE_RANGE;
        }
        else if(decision->strength < BPM_STRENGTH_LIMIT)
        {
            decision->reason = BPM_REASON_WEAK_REPEAT;
        }
        else
        {
            decision->accepted = true;
            decision->beatsPerMinute = beatsPerMinute;
        }
    }
}

static float bpm_getCorrelation(const struct bpm_estimator *estimator, uint32_t shift)
{
    return estimator->correlation[shift - BPM_SHORTEST_CORRELATION_SHIFT];
}

static float bpm_getWeightedCorrelation(const struct bpm_estimator *estimator, uint32_t shift)
{
    const float overlapShare = ((float)(BPM_WINDOW_SIZE - shift) / (float)BPM_WINDOW_SIZE);

    return (bpm_getCorrelation(estimator, shift) * overlapShare);
}

static bool bpm_isPeak(const struct bpm_estimator *estimator, uint32_t shift)
{
    const float height = bpm_getWeightedCorrelation(estimator, shift);
    const float heightBefore = bpm_getWeightedCorrelation(estimator, shift - 1U);
    const float heightAfter = bpm_getWeightedCorrelation(estimator, shift + 1U);

    return ((height > heightBefore) && (height >= heightAfter));
}

static bool bpm_isHigherPeak(const struct bpm_estimator *estimator, uint32_t shift, uint32_t highestShift)
{
    const bool isPeak = bpm_isPeak(estimator, shift);
    const bool isFirstPeak = (isPeak && (highestShift == BPM_NO_SHIFT));
    const bool isHigher = (isPeak && !isFirstPeak && (bpm_getWeightedCorrelation(estimator, shift) > bpm_getWeightedCorrelation(estimator, highestShift)));

    return (isFirstPeak || isHigher);
}

static uint32_t bpm_findHighestPeakNear(const struct bpm_estimator *estimator, uint32_t referenceShift, uint32_t divisor, uint32_t tolerancePercent, uint32_t shortestShift)
{
    const uint32_t allowedDistance = (tolerancePercent * referenceShift);
    uint32_t highestShift = BPM_NO_SHIFT;

    for(uint32_t shift = shortestShift; shift <= BPM_LONGEST_PERIOD_SHIFT; shift++)
    {
        const uint32_t scaledShift = (shift * divisor);
        const uint32_t distance = (scaledShift > referenceShift) ? (scaledShift - referenceShift) : (referenceShift - scaledShift);
        const bool isNear = ((distance * BPM_PERCENT) <= allowedDistance);
        const bool isHigherPeak = isNear && bpm_isHigherPeak(estimator, shift, highestShift);

        if(isHigherPeak)
        {
            highestShift = shift;
        }
    }

    return highestShift;
}

static uint32_t bpm_checkFasterRate(const struct bpm_estimator *estimator, uint32_t highestShift)
{
    const float highestHeight = bpm_getWeightedCorrelation(estimator, highestShift);
    const bool isFastRate = ((highestShift * BPM_FASTER_RATE_STRICT_FROM_BPM) <= BPM_ENVELOPE_VALUES_PER_MINUTE);
    const float fraction = isFastRate ? BPM_FASTER_RATE_STRICT_FRACTION : BPM_FASTER_RATE_FRACTION;
    uint32_t chosenShift = highestShift;
    bool isReplaced = false;

    for(uint32_t divisorIndex = 0U; (divisorIndex < BPM_FASTER_RATE_DIVISOR_COUNT) && !isReplaced; divisorIndex++)
    {
        const uint32_t candidateShift = bpm_findHighestPeakNear(estimator, highestShift, bpm_FasterRateDivisors[divisorIndex], BPM_FASTER_RATE_TOLERANCE_PERCENT, BPM_SHORTEST_CANDIDATE_SHIFT);

        if(candidateShift != BPM_NO_SHIFT)
        {
            const float candidateHeight = bpm_getWeightedCorrelation(estimator, candidateShift);

            if(candidateHeight >= (fraction * highestHeight))
            {
                chosenShift = candidateShift;
                isReplaced = true;
            }
        }
    }

    return chosenShift;
}

static uint32_t bpm_applyHoldRule(struct bpm_estimator *estimator, uint32_t newShift, uint32_t highestShift)
{
    struct bpm_hold_rule *holdRule = &estimator->holdRule;
    const uint32_t heldShift = holdRule->heldShift;
    uint32_t chosenShift = newShift;
    bool isDisagreement = false;

    if(heldShift != BPM_NO_SHIFT)
    {
        const uint32_t distance = (newShift > heldShift) ? (newShift - heldShift) : (heldShift - newShift);
        const bool isDifferent = ((distance * BPM_PERCENT) > (BPM_HOLD_TOLERANCE_PERCENT * heldShift));
        const uint32_t heldPeakShift = isDifferent ? bpm_findHighestPeakNear(estimator, heldShift, 1U, BPM_HOLD_TOLERANCE_PERCENT, BPM_SHORTEST_PERIOD_SHIFT) : BPM_NO_SHIFT;

        if(heldPeakShift != BPM_NO_SHIFT)
        {
            const float heldPeakHeight = bpm_getWeightedCorrelation(estimator, heldPeakShift);
            const float highestHeight = bpm_getWeightedCorrelation(estimator, highestShift);

            if(heldPeakHeight >= (BPM_HOLD_RIVAL_FRACTION * highestHeight))
            {
                const float newStrength = bpm_getCorrelation(estimator, newShift);

                isDisagreement = (newStrength >= BPM_STRENGTH_LIMIT);
                chosenShift = heldPeakShift;
            }
        }
    }

    if(isDisagreement)
    {
        holdRule->disagreementCount++;

        if(holdRule->disagreementCount >= BPM_HOLD_UPDATE_LIMIT)
        {
            chosenShift = newShift;
            holdRule->disagreementCount = 0U;
        }
    }
    else
    {
        holdRule->disagreementCount = 0U;
    }

    const float chosenStrength = bpm_getCorrelation(estimator, chosenShift);

    if(chosenStrength >= BPM_STRENGTH_LIMIT)
    {
        holdRule->heldShift = chosenShift;
        holdRule->weakUpdateCount = 0U;
    }
    else
    {
        holdRule->weakUpdateCount++;

        if(holdRule->weakUpdateCount >= BPM_HOLD_UPDATE_LIMIT)
        {
            holdRule->heldShift = BPM_NO_SHIFT;
            holdRule->weakUpdateCount = 0U;
        }
    }

    return chosenShift;
}

static float bpm_refinePeriod(const struct bpm_estimator *estimator, uint32_t shift)
{
    const float before = bpm_getCorrelation(estimator, shift - 1U);
    const float at = bpm_getCorrelation(estimator, shift);
    const float after = bpm_getCorrelation(estimator, shift + 1U);
    const float curvature = ((before - (2.0f * at)) + after);
    float offset = 0.0f;

    if(curvature < 0.0f)
    {
        offset = ((0.5f * (before - after)) / curvature);

        if(offset > BPM_REFINEMENT_OFFSET_LIMIT)
        {
            offset = BPM_REFINEMENT_OFFSET_LIMIT;
        }
        else if(offset < -BPM_REFINEMENT_OFFSET_LIMIT)
        {
            offset = -BPM_REFINEMENT_OFFSET_LIMIT;
        }
        else
        {
            /* Already inside the limit. */
        }
    }

    return ((float)shift + offset);
}

static void bpm_collectDecision(struct bpm_session_collection *session, const struct bpm_window_decision *decision)
{
    if(decision->accepted)
    {
        const float binPosition = ((decision->beatsPerMinute - BPM_LOWEST_BEATS_PER_MINUTE) * BPM_HISTOGRAM_BINS_PER_BPM);
        const uint32_t roundedBin = (binPosition > 0.0f) ? (uint32_t)(binPosition + 0.5f) : 0U;
        const uint32_t bin = (roundedBin < BPM_HISTOGRAM_SIZE) ? roundedBin : (BPM_HISTOGRAM_SIZE - 1U);
        const uint64_t endSample = (decision->lastSample + 1U);

        session->acceptedWindowCount++;
        session->histogram[bin]++;

        if(decision->firstSample >= session->coveredEndSample)
        {
            session->coveredSamples += (endSample - decision->firstSample);
            session->coveredEndSample = endSample;
        }
        else if(endSample > session->coveredEndSample)
        {
            session->coveredSamples += (endSample - session->coveredEndSample);
            session->coveredEndSample = endSample;
        }
        else
        {
            /* Already covered. */
        }
    }
    else
    {
        bpm_countRejections(session, decision->reason, 1U);
    }
}

static void bpm_countRejections(struct bpm_session_collection *session, enum bpm_reason reason, uint32_t windowCount)
{
    const uint32_t reasonIndex = ((uint32_t)reason - (uint32_t)BPM_REASON_NO_REPEAT);

    session->rejectedWindowCount += windowCount;

    if(reasonIndex < BPM_REJECTION_REASON_COUNT)
    {
        session->rejectionCounts[reasonIndex] += windowCount;
    }
}

static uint32_t bpm_findHistogramBin(const struct bpm_session_collection *session, uint32_t position)
{
    uint32_t countBelow = 0U;
    uint32_t bin = 0U;
    bool isFound = false;

    while((bin < BPM_HISTOGRAM_SIZE) && !isFound)
    {
        countBelow += session->histogram[bin];
        isFound = (countBelow > position);

        if(!isFound)
        {
            bin++;
        }
    }

    return bin;
}

static enum bpm_reason bpm_findMostFrequentReason(const struct bpm_session_collection *session)
{
    enum bpm_reason mostFrequentReason = BPM_REASON_NONE;
    uint32_t highestCount = 0U;

    for(uint32_t priority = 0U; priority < BPM_REJECTION_REASON_COUNT; priority++)
    {
        const enum bpm_reason reason = bpm_ReasonPriority[priority];
        const uint32_t count = session->rejectionCounts[(uint32_t)reason - (uint32_t)BPM_REASON_NO_REPEAT];

        if(count > highestCount)
        {
            mostFrequentReason = reason;
            highestCount = count;
        }
    }

    return mostFrequentReason;
}

/** @} */
