/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_FILTER FILTER
 * @{
 * @file
 * Murmur and BPM second-order-section band filters and two-stage one-pole envelope low-pass.
 */

#ifndef L1_FILTER_H
#define L1_FILTER_H

#include <stddef.h>

#define FILTER_SECTION_COUNT      2 /**< P08: one high-pass and one low-pass second-order section. */
#define FILTER_SECTION_STATE_SIZE 2 /**< Transposed direct form II state values per section. */

enum filter_kind
{
    FILTER_KIND_MURMUR, /**< High-pass 40 Hz, low-pass 1 kHz. */
    FILTER_KIND_BPM     /**< High-pass 40 Hz, low-pass 150 Hz. */
};

struct filter_instance
{
    enum filter_kind kind;
    float sectionState[FILTER_SECTION_COUNT][FILTER_SECTION_STATE_SIZE];
};

struct filter_envelope
{
    float firstState;
    float secondState;
};

/** Select the generated coefficients of a kind and clear the state. */
void filter_initialize(struct filter_instance *instance, enum filter_kind kind);

/** Clear the filter state while keeping its kind. */
void filter_clear(struct filter_instance *instance);

/** Run the band filter sections over sampleCount samples (in-place allowed). */
void filter_processBlock(struct filter_instance *instance, const float *input, float *output, size_t sampleCount);

/** Clear both envelope low-pass states. */
void filter_clearEnvelope(struct filter_envelope *envelope);

/** Run both one-pole envelope low-passes over sampleCount rectified samples (in-place allowed). */
void filter_smoothEnvelope(struct filter_envelope *envelope, const float *rectified, float *smoothed, size_t sampleCount);

#endif /* L1_FILTER_H */

/** @} */
