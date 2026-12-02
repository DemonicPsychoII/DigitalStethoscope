/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Implementation of the block processing of the L2_AUDIO module.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "audio_processing.h"

#include <stdbool.h>

#include "volume.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

/** One step of the 24-bit value in the left-aligned 32-bit sample. */
#define AUDIO_SAMPLE_STEP (256)

#define AUDIO_SAMPLE_MAXIMUM (8388607)  /**< Largest 24-bit value. */
#define AUDIO_SAMPLE_MINIMUM (-8388608) /**< Smallest 24-bit value. */

#define AUDIO_ROUNDING_OFFSET (0.5f) /**< Added away from zero before the conversion truncates toward zero. */

#define AUDIO_UNITY_GAIN_PERCENT (80U)

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

/** Gain for 81–95 % in equal steps in decibels: 16^((percent - 80) / 15). */
static const float audio_BoostGains[] = {
    1.203025036f,
    1.447269237f,
    1.741101127f,
    2.094588246f,
    2.519842100f,
    3.031433133f,
    3.646889954f,
    4.387299919f,
    5.278031643f,
    6.349604208f,
    7.638732831f,
    9.189586840f,
    11.055303040f,
    13.299806338f,
    16.0f,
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
 * @brief Map the potentiometer percentage to a listening gain.
 *
 * @param[in] volumePercent Potentiometer position in percent.
 *
 * @return Linear gain from 0 to 16.
 */
static float audio_getListeningGain(uint32_t volumePercent);

/**
 * @brief Run every listening path over one chunk and write the selected one as output.
 *
 * @param[in,out] paths Listening paths.
 * @param[in] monoSamples Mono working samples of the chunk.
 * @param[out] bpmFilteredSamples Output of the BPM filter for the chunk.
 * @param[out] outputSamples Output samples of the chunk.
 * @param[in] sampleCount Number of samples, at most AUDIO_PROCESSING_CHUNK_SIZE.
 * @param[in] gain Listening gain as a linear factor from 0 to 16.
 */
static void audio_processChunk(struct audio_listening_paths *paths, const int32_t *monoSamples, float *bpmFilteredSamples, int32_t *outputSamples, uint32_t sampleCount, float gain);

/**
 * @brief Sample of one listening path.
 *
 * @param[in] paths Listening paths with the current chunk.
 * @param[in] path Listening path.
 * @param[in] bpmFilteredSamples Output of the BPM filter for the chunk.
 * @param[in] index Sample in the chunk.
 *
 * @return Sample in 24-bit units.
 */
static float audio_getPathSample(const struct audio_listening_paths *paths, enum audio_listening_path path, const float *bpmFilteredSamples, uint32_t index);

/**
 * @brief Round to the nearest 24-bit value, saturate and left-align it in 32 bits.
 *
 * @param[in] value Sample in 24-bit units.
 *
 * @return Output sample with the low 8 bits cleared.
 */
static int32_t audio_convertToOutputSample(float value);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

void audio_beginListeningPaths(struct audio_listening_paths *paths, enum audio_listening_path selectedPath)
{
    filter_initialize(&paths->murmurFilter, FILTER_KIND_MURMUR);
    filter_initialize(&paths->bpmFilter, FILTER_KIND_BPM);

    paths->selectedPath = selectedPath;
    paths->fadingOutPath = selectedPath;
    paths->crossfadeSampleCount = AUDIO_CROSSFADE_SAMPLES;
}

void audio_processListeningBlock(struct audio_listening_paths *paths,
                                 const int32_t *monoSamples,
                                 float *bpmFilteredSamples,
                                 int32_t *outputSamples,
                                 uint32_t sampleCount,
                                 enum audio_listening_path requestedPath,
                                 uint32_t volumePercent)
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
        const uint32_t chunkSize = ((remaining < AUDIO_PROCESSING_CHUNK_SIZE) ? remaining : AUDIO_PROCESSING_CHUNK_SIZE);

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
        else
        {
            /* Neither clipped nor silent. */
        }
    }
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static float audio_getListeningGain(uint32_t volumePercent)
{
    float gain;

    if(volumePercent <= AUDIO_UNITY_GAIN_PERCENT)
    {
        gain = ((float)volumePercent / (float)AUDIO_UNITY_GAIN_PERCENT);
    }
    else
    {
        const uint32_t boostPercent = ((volumePercent < VOLUME_MAXIMUM_GAIN_PERCENT) ? volumePercent : VOLUME_MAXIMUM_GAIN_PERCENT);

        gain = audio_BoostGains[boostPercent - AUDIO_UNITY_GAIN_PERCENT - 1U];
    }

    return gain;
}

static void audio_processChunk(struct audio_listening_paths *paths, const int32_t *monoSamples, float *bpmFilteredSamples, int32_t *outputSamples, uint32_t sampleCount, float gain)
{
    const bool isBoosted = (gain > 1.0f);

    for(uint32_t index = 0U; index < sampleCount; index++)
    {
        /* The low 8 bits are clear, so the division is exact and keeps the sign. */
        paths->rawSamples[index] = (float)(monoSamples[index] / AUDIO_SAMPLE_STEP);
    }

    filter_processBlock(&paths->murmurFilter, paths->rawSamples, paths->murmurSamples, sampleCount);
    filter_processBlock(&paths->bpmFilter, paths->rawSamples, bpmFilteredSamples, sampleCount);

    for(uint32_t index = 0U; index < sampleCount; index++)
    {
        float value = audio_getPathSample(paths, paths->selectedPath, bpmFilteredSamples, index);

        if(paths->crossfadeSampleCount < AUDIO_CROSSFADE_SAMPLES)
        {
            paths->crossfadeSampleCount++;

            const float newPathGain = ((float)paths->crossfadeSampleCount / (float)AUDIO_CROSSFADE_SAMPLES);
            const float oldPathValue = audio_getPathSample(paths, paths->fadingOutPath, bpmFilteredSamples, index);

            value = ((value * newPathGain) + (oldPathValue * (1.0f - newPathGain)));
        }

        value *= gain;

        if(isBoosted)
        {
            value = filter_limitPeak(value);
        }

        outputSamples[index] = audio_convertToOutputSample(value);
    }
}

static float audio_getPathSample(const struct audio_listening_paths *paths, enum audio_listening_path path, const float *bpmFilteredSamples, uint32_t index)
{
    float value = paths->rawSamples[index];

    if(path == AUDIO_LISTENING_PATH_MURMUR)
    {
        value = paths->murmurSamples[index];
    }
    else if(path == AUDIO_LISTENING_PATH_BPM)
    {
        value = bpmFilteredSamples[index];
    }
    else
    {
        /* Raw applies no band filter. */
    }

    return value;
}

static int32_t audio_convertToOutputSample(float value)
{
    const float rounded = ((value >= 0.0f) ? (value + AUDIO_ROUNDING_OFFSET) : (value - AUDIO_ROUNDING_OFFSET));
    int32_t sample = 0;

    if(rounded >= (float)AUDIO_SAMPLE_MAXIMUM)
    {
        sample = AUDIO_SAMPLE_MAXIMUM;
    }
    else if(rounded <= (float)AUDIO_SAMPLE_MINIMUM)
    {
        sample = AUDIO_SAMPLE_MINIMUM;
    }
    else
    {
        sample = (int32_t)rounded;
    }

    return (sample * AUDIO_SAMPLE_STEP);
}

/** @} */
