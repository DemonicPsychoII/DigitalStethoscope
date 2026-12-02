/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Block processing of the audio path. Private to L2_AUDIO; pure C without driver access.
 */

#ifndef L2_AUDIO_PROCESSING_H
#define L2_AUDIO_PROCESSING_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdbool.h>
#include <stdint.h>

#include "audio.h"
#include "bpm.h"
#include "filter.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

/** The INMP441 does not drive the 8 bits after the 24-bit sample. */
#define AUDIO_SAMPLE_MASK (0xFFFFFF00U)

#define AUDIO_FULL_VOLUME_PERCENT (100U)

/** P09: 20 ms at 16 kHz. */
#define AUDIO_CROSSFADE_SAMPLES (320U)

/** Samples that one pass of audio_processListeningBlock converts; one block of P01. */
#define AUDIO_PROCESSING_CHUNK_SIZE (64U)

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Listening paths of the audio thread with their filters and the crossfade between them. */
struct audio_listening_paths
{
    struct filter_instance murmurFilter;                    /**< Murmur listening path. */
    struct filter_instance bpmFilter;                       /**< BPM listening path and analysis input. */
    enum audio_listening_path selectedPath;                 /**< Path that plays, or fades in during a crossfade. */
    enum audio_listening_path fadingOutPath;                /**< Path that fades out during a crossfade. */
    uint32_t crossfadeSampleCount;                          /**< Samples of the crossfade so far; AUDIO_CROSSFADE_SAMPLES when none runs. */
    float rawSamples[AUDIO_PROCESSING_CHUNK_SIZE];          /**< Raw path of the current chunk, in 24-bit units. */
    float murmurSamples[AUDIO_PROCESSING_CHUNK_SIZE];       /**< Murmur path of the current chunk. */
    float limiterDelaySamples[AUDIO_PROCESSING_CHUNK_SIZE]; /**< Queued samples after listening gain, oldest first. */
    float limiterDelayPeak;                                 /**< Highest absolute value of the queued samples. */
    float limiterEnvelope;                                  /**< Peak envelope carried across chunks for limiter release. */
    float limiterGain;                                      /**< Limiter gain at the end of the last chunk. */
    float appliedListeningGain;                             /**< Listening gain at the end of the last chunk. */
    bool hasAppliedListeningGain;                           /**< Whether the initial listening gain is set. */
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
 * @brief Reset filter, volume and limiter state and select the initial path.
 *
 * @param[out] paths Listening paths.
 * @param[in] selectedPath Path to play.
 */
void audio_beginListeningPaths(struct audio_listening_paths *paths, enum audio_listening_path selectedPath);

/**
 * @brief Run every listening path and write the delayed, volume-adjusted, limited playback.
 *
 * A requested path that differs from the selected one starts a crossfade of AUDIO_CROSSFADE_SAMPLES.
 *
 * @param[in,out] paths Listening paths.
 * @param[in] monoSamples Mono working samples: 24-bit values left-aligned in 32 bits.
 * @param[out] bpmFilteredSamples Current output of the BPM filter, the analysis input.
 * @param[out] outputSamples Output samples in the format of monoSamples; may be the same array.
 * @param[in] sampleCount Number of samples.
 * @param[in] requestedPath Path of the switch position.
 * @param[in] volumePercent Volume, 0 to 100; higher values count as 100.
 */
void audio_processListeningBlock(struct audio_listening_paths *paths,
                                 const int32_t *monoSamples,
                                 float *bpmFilteredSamples,
                                 int32_t *outputSamples,
                                 uint32_t sampleCount,
                                 enum audio_listening_path requestedPath,
                                 uint32_t volumePercent);

/**
 * @brief Count the clipped and the silent samples of an unfiltered block.
 *
 * @param[in] monoSamples Mono working samples: 24-bit values left-aligned in 32 bits.
 * @param[in] sampleCount Number of samples.
 * @param[out] counts Samples at a 24-bit limit and samples of exactly 0.
 */
void audio_countClippedAndSilentSamples(const int32_t *monoSamples, uint32_t sampleCount, struct bpm_clipping_and_silence_counts *counts);

#endif /* L2_AUDIO_PROCESSING_H */

/** @} */
