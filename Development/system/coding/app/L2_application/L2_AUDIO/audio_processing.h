/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Private block processing (filtering, crossfade, gain, look-ahead limiter) for L2_AUDIO.
 */

#ifndef L2_AUDIO_PROCESSING_H
#define L2_AUDIO_PROCESSING_H

#include <stdbool.h>
#include <stdint.h>

#include "audio.h"
#include "bpm.h"
#include "filter.h"

#define AUDIO_SAMPLE_MASK           (0xFFFFFF00U) /**< INMP441 leaves the low 8 bits undriven. */
#define AUDIO_FULL_VOLUME_PERCENT   (100U)
#define AUDIO_CROSSFADE_SAMPLES     (320U) /**< P09: 20 ms at 16 kHz. */
#define AUDIO_PROCESSING_CHUNK_SIZE (64U)  /**< P01 block size. */

struct audio_listening_paths
{
    struct filter_instance murmurFilter;
    struct filter_instance bpmFilter;
    enum audio_listening_path selectedPath;
    enum audio_listening_path fadingOutPath;
    uint32_t crossfadeSampleCount;
    float rawSamples[AUDIO_PROCESSING_CHUNK_SIZE];
    float murmurSamples[AUDIO_PROCESSING_CHUNK_SIZE];
    float limiterDelaySamples[AUDIO_PROCESSING_CHUNK_SIZE];
    float limiterDelayPeak;
    float limiterEnvelope;
    float limiterGain;
    float appliedListeningGain;
    bool hasAppliedListeningGain;
};

/** Reset filter, volume, and limiter state and select the initial listening path. */
void audio_beginListeningPaths(struct audio_listening_paths *paths, enum audio_listening_path selectedPath);

/** Run all listening paths, crossfade, gain, and look-ahead limiter over sampleCount samples. */
void audio_processListeningBlock(struct audio_listening_paths *paths, const int32_t *monoSamples, float *bpmFilteredSamples, int32_t *outputSamples, uint32_t sampleCount, enum audio_listening_path requestedPath, uint32_t volumePercent);

/** Count 24-bit clipped and zero-valued samples in an unfiltered mono block. */
void audio_countClippedAndSilentSamples(const int32_t *monoSamples, uint32_t sampleCount, struct bpm_clipping_and_silence_counts *counts);

#endif /* L2_AUDIO_PROCESSING_H */

/** @} */
