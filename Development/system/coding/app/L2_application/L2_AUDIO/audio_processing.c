/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Implementation of L2_AUDIO block processing.
 */

#include "audio_processing.h"

#include <math.h>
#include <string.h>

#include "volume.h"

#define AUDIO_SAMPLE_STEP            (256)
#define AUDIO_SAMPLE_MAXIMUM         (8388607)
#define AUDIO_SAMPLE_MINIMUM         (-8388608)
#define AUDIO_LIMITER_CEILING        (7130316.8f)
#define AUDIO_LIMITER_RELEASE_FACTOR (0.973686f)
#define AUDIO_OUTPUT_CEILING         (7130316) /**< Largest integer magnitude within 85% full scale. */
#define AUDIO_UNITY_GAIN_PERCENT     (80U)

/** Gain for 81-95% in equal dB steps: 16^((percent - 80) / 15). */
static const float audio_BoostGains[] = {
    1.203025036f, 1.447269237f, 1.741101127f, 2.094588246f, 2.519842100f, 3.031433133f, 3.646889954f, 4.387299919f, 5.278031643f, 6.349604208f, 7.638732831f, 9.189586840f, 11.055303040f, 13.299806338f, 16.0f};

static float audio_getListeningGain(uint32_t volumePercent)
{
    if(volumePercent <= AUDIO_UNITY_GAIN_PERCENT)
    {
        return ((float)volumePercent / (float)AUDIO_UNITY_GAIN_PERCENT);
    }

    const uint32_t boostPercent = (volumePercent < VOLUME_MAXIMUM_GAIN_PERCENT) ? volumePercent : VOLUME_MAXIMUM_GAIN_PERCENT;
    return audio_BoostGains[boostPercent - AUDIO_UNITY_GAIN_PERCENT - 1U];
}

static void audio_processChunk(struct audio_listening_paths *paths, const int32_t *monoSamples, float *bpmFilteredSamples, int32_t *outputSamples, uint32_t sampleCount, float gain)
{
    if(!paths->hasAppliedListeningGain)
    {
        paths->appliedListeningGain = gain;
        paths->hasAppliedListeningGain = true;
    }

    const float inverseSampleCount = (1.0f / (float)sampleCount);
    const float listeningGainChange = (gain - paths->appliedListeningGain);
    float currentSamples[AUDIO_PROCESSING_CHUNK_SIZE];
    float currentBlockPeak = 0.0f;

    for(uint32_t index = 0U; index < sampleCount; index++)
    {
        /* Low 8 bits are clear, so division by 256 is exact and preserves sign. */
        paths->rawSamples[index] = (float)(monoSamples[index] / AUDIO_SAMPLE_STEP);
    }

    filter_processBlock(&paths->murmurFilter, paths->rawSamples, paths->murmurSamples, sampleCount);
    filter_processBlock(&paths->bpmFilter, paths->rawSamples, bpmFilteredSamples, sampleCount);

    const float *selectedSamples = (paths->selectedPath == AUDIO_LISTENING_PATH_MURMUR) ? paths->murmurSamples : ((paths->selectedPath == AUDIO_LISTENING_PATH_BPM) ? bpmFilteredSamples : paths->rawSamples);
    const float *fadingOutSamples = (paths->fadingOutPath == AUDIO_LISTENING_PATH_MURMUR) ? paths->murmurSamples : ((paths->fadingOutPath == AUDIO_LISTENING_PATH_BPM) ? bpmFilteredSamples : paths->rawSamples);

    for(uint32_t index = 0U; index < sampleCount; index++)
    {
        float value = selectedSamples[index];

        if(paths->crossfadeSampleCount < AUDIO_CROSSFADE_SAMPLES)
        {
            paths->crossfadeSampleCount++;
            const float newPathGain = ((float)paths->crossfadeSampleCount / (float)AUDIO_CROSSFADE_SAMPLES);
            value = ((value * newPathGain) + (fadingOutSamples[index] * (1.0f - newPathGain)));
        }

        const float sampleGain = (paths->appliedListeningGain + (listeningGainChange * ((float)(index + 1U) * inverseSampleCount)));
        currentSamples[index] = (value * sampleGain);
        currentBlockPeak = fmaxf(currentBlockPeak, fabsf(currentSamples[index]));
    }

    /* Hold the previous peak while its samples play, and anticipate the next peak. */
    const float upcomingPeak = fmaxf(currentBlockPeak, paths->limiterDelayPeak);
    paths->limiterEnvelope = fmaxf(upcomingPeak, paths->limiterEnvelope * AUDIO_LIMITER_RELEASE_FACTOR);

    const float targetLimiterGain = (paths->limiterEnvelope > AUDIO_LIMITER_CEILING) ? (AUDIO_LIMITER_CEILING / paths->limiterEnvelope) : 1.0f;
    const float limiterGainChange = (targetLimiterGain - paths->limiterGain);

    for(uint32_t index = 0U; index < sampleCount; index++)
    {
        const float sampleLimiterGain = (paths->limiterGain + (limiterGainChange * ((float)(index + 1U) * inverseSampleCount)));
        const int32_t rounded = (int32_t)roundf(paths->limiterDelaySamples[index] * sampleLimiterGain);
        const int32_t clamped = (rounded > AUDIO_OUTPUT_CEILING) ? AUDIO_OUTPUT_CEILING : ((rounded < -AUDIO_OUTPUT_CEILING) ? -AUDIO_OUTPUT_CEILING : rounded);

        outputSamples[index] = (clamped * AUDIO_SAMPLE_STEP);
    }

    const uint32_t retainedSampleCount = (AUDIO_PROCESSING_CHUNK_SIZE - sampleCount);
    if(retainedSampleCount > 0U)
    {
        memmove(paths->limiterDelaySamples, &paths->limiterDelaySamples[sampleCount], retainedSampleCount * sizeof(float));
        for(uint32_t index = 0U; index < retainedSampleCount; index++)
        {
            currentBlockPeak = fmaxf(currentBlockPeak, fabsf(paths->limiterDelaySamples[index]));
        }
    }

    memcpy(&paths->limiterDelaySamples[retainedSampleCount], currentSamples, sampleCount * sizeof(float));
    paths->appliedListeningGain = gain;
    paths->limiterDelayPeak = currentBlockPeak;
    paths->limiterGain = targetLimiterGain;
}

void audio_beginListeningPaths(struct audio_listening_paths *paths, enum audio_listening_path selectedPath)
{
    (void)memset(paths, 0, sizeof(*paths));
    filter_initialize(&paths->murmurFilter, FILTER_KIND_MURMUR);
    filter_initialize(&paths->bpmFilter, FILTER_KIND_BPM);
    paths->selectedPath = selectedPath;
    paths->fadingOutPath = selectedPath;
    paths->crossfadeSampleCount = AUDIO_CROSSFADE_SAMPLES;
    paths->limiterGain = 1.0f;
}

void audio_processListeningBlock(struct audio_listening_paths *paths, const int32_t *monoSamples, float *bpmFilteredSamples, int32_t *outputSamples, uint32_t sampleCount, enum audio_listening_path requestedPath, uint32_t volumePercent)
{
    const float gain = audio_getListeningGain(volumePercent);
    uint32_t first = 0U;

    if(requestedPath != paths->selectedPath)
    {
        /* A change during a crossfade starts the new one from the path that was fading in. */
        paths->fadingOutPath = paths->selectedPath;
        paths->selectedPath = requestedPath;
        paths->crossfadeSampleCount = 0U;
    }

    while(first < sampleCount)
    {
        const uint32_t remaining = (sampleCount - first);
        const uint32_t chunkSize = (remaining < AUDIO_PROCESSING_CHUNK_SIZE) ? remaining : AUDIO_PROCESSING_CHUNK_SIZE;

        audio_processChunk(paths, &monoSamples[first], &bpmFilteredSamples[first], &outputSamples[first], chunkSize, gain);
        first += chunkSize;
    }
}

void audio_countClippedAndSilentSamples(const int32_t *monoSamples, uint32_t sampleCount, struct bpm_clipping_and_silence_counts *counts)
{
    counts->clippedSamples = 0U;
    counts->silentSamples = 0U;

    for(uint32_t index = 0U; index < sampleCount; index++)
    {
        const int32_t value = (monoSamples[index] / AUDIO_SAMPLE_STEP);

        if((value == AUDIO_SAMPLE_MAXIMUM) || (value == AUDIO_SAMPLE_MINIMUM))
        {
            counts->clippedSamples++;
        }
        else if(value == 0)
        {
            counts->silentSamples++;
        }
    }
}

/** @} */
