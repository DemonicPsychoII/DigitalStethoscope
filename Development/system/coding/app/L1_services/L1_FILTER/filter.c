/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_FILTER
 * @{
 * @file
 * Implementation of the L1_FILTER band filters and the envelope low-pass.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "filter.h"

#include <stdbool.h>

#include "filter_coefficients.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define FILTER_SAMPLE_FULL_SCALE    (8388608.0f)
#define FILTER_MURMUR_LIMITER_KNEE  (0.75f * FILTER_SAMPLE_FULL_SCALE)
#define FILTER_MURMUR_LIMITER_RANGE ((0.9375f * FILTER_SAMPLE_FULL_SCALE) - FILTER_MURMUR_LIMITER_KNEE)

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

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
 * @brief Compress peaks above the Murmur limiter knee.
 *
 * @param[in] value Equalized sample in 24-bit units.
 *
 * @return Sample within the Murmur output ceiling.
 */
static float filter_limitMurmurPeak(float value);

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

void filter_initialize(struct filter_instance *instance, enum filter_kind kind)
{
    instance->kind = kind;
    filter_clear(instance);
}

void filter_clear(struct filter_instance *instance)
{
    for(size_t section = 0U; section < FILTER_MURMUR_SECTION_COUNT; section++)
    {
        for(size_t value = 0U; value < FILTER_SECTION_STATE_SIZE; value++)
        {
            instance->sectionState[section][value] = 0.0f;
        }
    }
}

void filter_processBlock(struct filter_instance *instance, const float *input, float *output, size_t sampleCount)
{
    const bool isMurmur = (instance->kind == FILTER_KIND_MURMUR);
    const struct filter_section_coefficients *sections = (isMurmur ? filter_MurmurSections : filter_BPMSections);
    const size_t sectionCount = (isMurmur ? FILTER_MURMUR_SECTION_COUNT : FILTER_BPM_SECTION_COUNT);

    for(size_t sample = 0U; sample < sampleCount; sample++)
    {
        float value = input[sample];

        for(size_t section = 0U; section < sectionCount; section++)
        {
            const struct filter_section_coefficients *coefficients = &sections[section];
            float *state = instance->sectionState[section];
            const float sectionOutput = ((coefficients->b0 * value) + state[0]);

            state[0] = ((coefficients->b1 * value) - (coefficients->a1 * sectionOutput) + state[1]);
            state[1] = ((coefficients->b2 * value) - (coefficients->a2 * sectionOutput));
            value = sectionOutput;
        }

        output[sample] = (isMurmur ? filter_limitMurmurPeak(value) : value);
    }
}

void filter_clearEnvelope(struct filter_envelope *envelope)
{
    envelope->firstState = 0.0f;
    envelope->secondState = 0.0f;
}

void filter_smoothEnvelope(struct filter_envelope *envelope, const float *rectified, float *smoothed, size_t sampleCount)
{
    float firstState = envelope->firstState;
    float secondState = envelope->secondState;

    for(size_t sample = 0U; sample < sampleCount; sample++)
    {
        firstState = (firstState + (filter_EnvelopeCoefficient * (rectified[sample] - firstState)));
        secondState = (secondState + (filter_EnvelopeCoefficient * (firstState - secondState)));
        smoothed[sample] = secondState;
    }

    envelope->firstState = firstState;
    envelope->secondState = secondState;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static float filter_limitMurmurPeak(float value)
{
    const bool isNegative = (value < 0.0f);
    const float magnitude = (isNegative ? -value : value);
    float limitedValue = value;

    if(magnitude > FILTER_MURMUR_LIMITER_KNEE)
    {
        const float excess = (magnitude - FILTER_MURMUR_LIMITER_KNEE);
        const float compressedExcess = ((excess * FILTER_MURMUR_LIMITER_RANGE) / (FILTER_MURMUR_LIMITER_RANGE + excess));
        const float limitedMagnitude = (FILTER_MURMUR_LIMITER_KNEE + compressedExcess);

        limitedValue = (isNegative ? -limitedMagnitude : limitedMagnitude);
    }

    return limitedValue;
}

/** @} */
