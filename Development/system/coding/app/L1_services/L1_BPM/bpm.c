/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_BPM
 * @{
 * @file
 * Implementation of the L1_BPM envelope (stages A-B) and estimation (stages C-E) pipeline.
 */

#include "bpm.h"

#include <math.h>
#include <string.h>

#define BPM_SMOOTHING_CHUNK_SIZE          64U
#define BPM_MICROPHONE_SAMPLES_PER_WINDOW (BPM_WINDOW_SIZE * BPM_SAMPLES_PER_ENVELOPE_VALUE)
#define BPM_SAMPLE_LIMIT_PERCENT          1U
#define BPM_SHORTEST_PERIOD_SHIFT         30U  /**< 200 BPM. */
#define BPM_SHORTEST_CANDIDATE_SHIFT      20U  /**< 300 BPM, shortest faster-rate candidate. */
#define BPM_LONGEST_PERIOD_SHIFT          200U /**< 30 BPM. */
#define BPM_ENVELOPE_VALUES_PER_MINUTE    6000U
#define BPM_LOWEST_BEATS_PER_MINUTE       30.0f
#define BPM_HIGHEST_BEATS_PER_MINUTE      200.0f
#define BPM_STRENGTH_LIMIT                0.4f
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

#ifndef BPM_AFTER_WINDOW_VALUE_COPY
#define BPM_AFTER_WINDOW_VALUE_COPY(value) ((void)(value))
#endif

_Static_assert(sizeof(float) == sizeof(unsigned int), "an envelope value holds the bit pattern of a float");

static const uint32_t bpm_FasterRateDivisors[] = {4U, 3U, 2U};

static const enum bpm_reason bpm_ReasonPriority[BPM_REJECTION_REASON_COUNT] = {
    BPM_REASON_CLIPPING, BPM_REASON_NO_MICROPHONE_SIGNAL, BPM_REASON_NO_REPEAT, BPM_REASON_OUTSIDE_RANGE, BPM_REASON_WEAK_REPEAT, BPM_REASON_ANALYSIS_LATE};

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

    for(uint32_t value = 0U; value < BPM_WINDOW_SIZE; value++)
    {
        sum += window[value];
    }

    const float mean = (sum / (float)BPM_WINDOW_SIZE);
    if(mean <= 0.0f)
    {
        return false;
    }

    float logarithmSum = 0.0f;
    bool hasPattern = false;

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

        if(shift < BPM_LONGEST_CORRELATION_SHIFT)
        {
            firstPartEnergy += (window[overlap - 1U] * window[overlap - 1U]);
            secondPartEnergy += (window[shift] * window[shift]);
        }

        for(uint32_t value = 0U; value < overlap; value++)
        {
            product += (window[value] * window[value + shift]);
        }

        estimator->correlation[shift - BPM_SHORTEST_CORRELATION_SHIFT] = ((firstPartEnergy > 0.0f) && (secondPartEnergy > 0.0f)) ? (product / sqrtf(firstPartEnergy * secondPartEnergy)) : 0.0f;
    }
}

static float bpm_getWeightedCorrelation(const struct bpm_estimator *estimator, uint32_t shift)
{
    return (estimator->correlation[shift - BPM_SHORTEST_CORRELATION_SHIFT] * ((float)(BPM_WINDOW_SIZE - shift) / (float)BPM_WINDOW_SIZE));
}

static uint32_t bpm_findHighestPeakNear(const struct bpm_estimator *estimator, uint32_t referenceShift, uint32_t divisor, uint32_t tolerancePercent, uint32_t shortestShift)
{
    const uint32_t allowedDistance = (tolerancePercent * referenceShift);
    uint32_t highestShift = 0U;
    float highestHeight = 0.0f;

    for(uint32_t shift = shortestShift; shift <= BPM_LONGEST_PERIOD_SHIFT; shift++)
    {
        const uint32_t scaledShift = (shift * divisor);
        const uint32_t distance = (scaledShift > referenceShift) ? (scaledShift - referenceShift) : (referenceShift - scaledShift);
        if((distance * 100U) > allowedDistance)
        {
            continue;
        }

        const float height = bpm_getWeightedCorrelation(estimator, shift);
        if((height > bpm_getWeightedCorrelation(estimator, shift - 1U)) &&
           (height >= bpm_getWeightedCorrelation(estimator, shift + 1U)) &&
           ((highestShift == 0U) || (height > highestHeight)))
        {
            highestShift = shift;
            highestHeight = height;
        }
    }

    return highestShift;
}

static uint32_t bpm_checkFasterRate(const struct bpm_estimator *estimator, uint32_t highestShift)
{
    const float highestHeight = bpm_getWeightedCorrelation(estimator, highestShift);
    const bool isFastRate = ((highestShift * BPM_FASTER_RATE_STRICT_FROM_BPM) <= BPM_ENVELOPE_VALUES_PER_MINUTE);
    const float fraction = isFastRate ? BPM_FASTER_RATE_STRICT_FRACTION : BPM_FASTER_RATE_FRACTION;
    const size_t divisorCount = (sizeof(bpm_FasterRateDivisors) / sizeof(bpm_FasterRateDivisors[0]));

    for(size_t index = 0U; index < divisorCount; index++)
    {
        const uint32_t candidateShift = bpm_findHighestPeakNear(estimator, highestShift, bpm_FasterRateDivisors[index], BPM_FASTER_RATE_TOLERANCE_PERCENT, BPM_SHORTEST_CANDIDATE_SHIFT);
        if((candidateShift != 0U) && (bpm_getWeightedCorrelation(estimator, candidateShift) >= (fraction * highestHeight)))
        {
            return candidateShift;
        }
    }

    return highestShift;
}

static uint32_t bpm_applyHoldRule(struct bpm_estimator *estimator, uint32_t newShift, uint32_t highestShift)
{
    struct bpm_hold_rule *holdRule = &estimator->holdRule;
    const uint32_t heldShift = holdRule->heldShift;
    uint32_t chosenShift = newShift;
    bool isDisagreement = false;

    if(heldShift != 0U)
    {
        const uint32_t distance = (newShift > heldShift) ? (newShift - heldShift) : (heldShift - newShift);
        const uint32_t heldPeakShift = ((distance * 100U) > (BPM_HOLD_TOLERANCE_PERCENT * heldShift))
                                           ? bpm_findHighestPeakNear(estimator, heldShift, 1U, BPM_HOLD_TOLERANCE_PERCENT, BPM_SHORTEST_PERIOD_SHIFT)
                                           : 0U;

        if((heldPeakShift != 0U) &&
           (bpm_getWeightedCorrelation(estimator, heldPeakShift) >= (BPM_HOLD_RIVAL_FRACTION * bpm_getWeightedCorrelation(estimator, highestShift))))
        {
            isDisagreement = (estimator->correlation[newShift - BPM_SHORTEST_CORRELATION_SHIFT] >= BPM_STRENGTH_LIMIT);
            chosenShift = heldPeakShift;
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

    if(estimator->correlation[chosenShift - BPM_SHORTEST_CORRELATION_SHIFT] >= BPM_STRENGTH_LIMIT)
    {
        holdRule->heldShift = chosenShift;
        holdRule->weakUpdateCount = 0U;
        return chosenShift;
    }

    holdRule->weakUpdateCount++;
    if(holdRule->weakUpdateCount >= BPM_HOLD_UPDATE_LIMIT)
    {
        holdRule->heldShift = 0U;
        holdRule->weakUpdateCount = 0U;
    }

    return chosenShift;
}

static float bpm_refinePeriod(const struct bpm_estimator *estimator, uint32_t shift)
{
    const uint32_t index = (shift - BPM_SHORTEST_CORRELATION_SHIFT);
    const float before = estimator->correlation[index - 1U];
    const float at = estimator->correlation[index];
    const float after = estimator->correlation[index + 1U];
    const float curvature = ((before - (2.0f * at)) + after);

    if(curvature >= 0.0f)
    {
        return (float)shift;
    }

    const float offset = ((0.5f * (before - after)) / curvature);
    return ((float)shift + fmaxf(-BPM_REFINEMENT_OFFSET_LIMIT, fminf(BPM_REFINEMENT_OFFSET_LIMIT, offset)));
}

static void bpm_decidePeriod(struct bpm_estimator *estimator, struct bpm_window_decision *decision)
{
    uint32_t highestShift = 0U;
    float highestHeight = 0.0f;

    for(uint32_t shift = BPM_SHORTEST_PERIOD_SHIFT; shift <= BPM_LONGEST_PERIOD_SHIFT; shift++)
    {
        const float height = bpm_getWeightedCorrelation(estimator, shift);
        if((height > bpm_getWeightedCorrelation(estimator, shift - 1U)) &&
           (height >= bpm_getWeightedCorrelation(estimator, shift + 1U)) &&
           ((highestShift == 0U) || (height > highestHeight)))
        {
            highestShift = shift;
            highestHeight = height;
        }
    }

    if(highestShift == 0U)
    {
        decision->reason = BPM_REASON_NO_REPEAT;
        return;
    }

    const uint32_t newShift = bpm_checkFasterRate(estimator, highestShift);
    const uint32_t chosenShift = bpm_applyHoldRule(estimator, newShift, highestShift);
    const float period = bpm_refinePeriod(estimator, chosenShift);
    const float beatsPerMinute = (roundf(((float)BPM_ENVELOPE_VALUES_PER_MINUTE / period) * BPM_HISTOGRAM_BINS_PER_BPM) / BPM_HISTOGRAM_BINS_PER_BPM);

    decision->strength = estimator->correlation[chosenShift - BPM_SHORTEST_CORRELATION_SHIFT];

    if((beatsPerMinute < BPM_LOWEST_BEATS_PER_MINUTE) || (beatsPerMinute > BPM_HIGHEST_BEATS_PER_MINUTE))
    {
        decision->reason = BPM_REASON_OUTSIDE_RANGE;
        return;
    }

    if(decision->strength < BPM_STRENGTH_LIMIT)
    {
        decision->reason = BPM_REASON_WEAK_REPEAT;
        return;
    }

    decision->accepted = true;
    decision->beatsPerMinute = beatsPerMinute;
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

static void bpm_collectDecision(struct bpm_session_collection *session, const struct bpm_window_decision *decision)
{
    if(!decision->accepted)
    {
        bpm_countRejections(session, decision->reason, 1U);
        return;
    }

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
}

static uint32_t bpm_findHistogramBin(const struct bpm_session_collection *session, uint32_t position)
{
    uint32_t countBelow = 0U;

    for(uint32_t bin = 0U; bin < BPM_HISTOGRAM_SIZE; bin++)
    {
        countBelow += session->histogram[bin];
        if(countBelow > position)
        {
            return bin;
        }
    }

    return BPM_HISTOGRAM_SIZE;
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
    return ((startedCount - updateCount) <= BPM_UPDATE_INTERVAL);
}

struct bpm_window_decision bpm_decideWindow(struct bpm_estimator *estimator, const struct bpm_clipping_and_silence_counts *clippingAndSilenceCounts, uint32_t updateCount)
{
    const uint32_t sampleLimit = ((BPM_MICROPHONE_SAMPLES_PER_WINDOW * BPM_SAMPLE_LIMIT_PERCENT) / 100U);
    const uint64_t firstSample = ((uint64_t)(updateCount - BPM_WINDOW_SIZE) * BPM_SAMPLES_PER_ENVELOPE_VALUE);
    struct bpm_window_decision decision = {
        .firstSample = firstSample,
        .lastSample = ((firstSample + (uint64_t)BPM_MICROPHONE_SAMPLES_PER_WINDOW) - 1U),
    };

    if(clippingAndSilenceCounts->clippedSamples > sampleLimit)
    {
        decision.reason = BPM_REASON_CLIPPING;
    }
    else if(clippingAndSilenceCounts->silentSamples > sampleLimit)
    {
        decision.reason = BPM_REASON_NO_MICROPHONE_SIGNAL;
    }
    else if(!bpm_applyLogStep(estimator->window))
    {
        decision.reason = BPM_REASON_NO_REPEAT;
    }
    else
    {
        bpm_correlateWindow(estimator);
        bpm_decidePeriod(estimator, &decision);
    }

    bpm_collectDecision(&estimator->session, &decision);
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
    const bool isShareReached = ((acceptedCount > 0U) && ((acceptedCount * 2U) >= decisionCount));
    const bool isCoverageReached = ((session->coveredSamples * 100U) >= (sessionLengthSamples * BPM_VALID_COVERAGE_PERCENT));
    struct bpm_session_result result = {
        .coveredSamples = session->coveredSamples,
    };

    if(isShareReached && isCoverageReached)
    {
        const uint32_t upperPosition = (session->acceptedWindowCount / 2U);
        const uint32_t lowerPosition = ((session->acceptedWindowCount % 2U) == 0U) ? (upperPosition - 1U) : upperPosition;
        const float medianBin = ((float)(bpm_findHistogramBin(session, lowerPosition) + bpm_findHistogramBin(session, upperPosition)) / 2.0f);

        result.valid = true;
        result.beatsPerMinute = (BPM_LOWEST_BEATS_PER_MINUTE + (medianBin / BPM_HISTOGRAM_BINS_PER_BPM));
    }
    else
    {
        result.reason = bpm_findMostFrequentReason(session);
    }

    return result;
}

/** @} */
