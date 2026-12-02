/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_FILTER FILTER
 * @{
 * @file
 * Header of the L1_FILTER module: the Murmur and BPM band filters as chains of
 * second-order sections and the two-stage one-pole envelope low-pass; pure C.
 */

#ifndef L1_FILTER_H
#define L1_FILTER_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stddef.h>

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define FILTER_MURMUR_SECTION_COUNT 4U /**< P08: two band edges and two peaking sections. */
#define FILTER_BPM_SECTION_COUNT    2U /**< P08: two band edges. */
#define FILTER_SECTION_STATE_SIZE   2U /**< Remembered values of one section in transposed direct form II. */

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Band filters of P08. */
enum filter_kind
{
    FILTER_KIND_MURMUR, /**< 62 Hz to 1 kHz listening band with equalization and peak limiting. */
    FILTER_KIND_BPM     /**< High-pass 40 Hz, then low-pass 150 Hz. */
};

/** Caller-owned band filter. */
struct filter_instance
{
    enum filter_kind kind;                                                      /**< Selects the coefficient table. */
    float sectionState[FILTER_MURMUR_SECTION_COUNT][FILTER_SECTION_STATE_SIZE]; /**< Two state values per section. */
};

/** Caller-owned state of the two one-pole envelope low-passes in a row. */
struct filter_envelope
{
    float firstState;  /**< Output of the first low-pass. */
    float secondState; /**< Output of the second low-pass. */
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
 * @brief Select the generated coefficients of a kind and clear the state.
 *
 * @param[out] instance Filter instance.
 * @param[in] kind Band filter.
 */
void filter_initialize(struct filter_instance *instance, enum filter_kind kind);

/**
 * @brief Clear the state; the kind stays.
 *
 * @param[in,out] instance Filter instance.
 */
void filter_clear(struct filter_instance *instance);

/**
 * @brief Compress peak magnitudes above 75 % of full scale.
 *
 * @param[in] value Sample in 24-bit units.
 *
 * @return Sample within 93.75 % of full scale.
 */
float filter_limitPeak(float value);

/**
 * @brief Run the sections of the kind and limit Murmur output peaks.
 *
 * @param[in,out] instance Filter instance.
 * @param[in] input Samples in 24-bit units.
 * @param[out] output Filtered samples; may be the same array as input.
 * @param[in] sampleCount Number of samples.
 */
void filter_processBlock(struct filter_instance *instance, const float *input, float *output, size_t sampleCount);

/**
 * @brief Clear both envelope low-pass states.
 *
 * @param[out] envelope Envelope low-pass.
 */
void filter_clearEnvelope(struct filter_envelope *envelope);

/**
 * @brief Run both one-pole low-passes over the samples in order.
 *
 * @param[in,out] envelope Envelope low-pass.
 * @param[in] rectified Rectified samples.
 * @param[out] smoothed Smoothed samples; may be the same array as rectified.
 * @param[in] sampleCount Number of samples.
 */
void filter_smoothEnvelope(struct filter_envelope *envelope, const float *rectified, float *smoothed, size_t sampleCount);

#endif /* L1_FILTER_H */

/** @} */
