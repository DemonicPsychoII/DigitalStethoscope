/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_FILTER
 * @{
 * @file
 * Implementation of the L1_FILTER band filters and envelope low-pass.
 */

#include "filter.h"

#include <string.h>

#include "filter_coefficients.h"

void filter_initialize(struct filter_instance *instance, enum filter_kind kind)
{
    instance->kind = kind;
    filter_clear(instance);
}

void filter_clear(struct filter_instance *instance)
{
    (void)memset(instance->sectionState, 0, sizeof(instance->sectionState));
}

void filter_processBlock(struct filter_instance *instance, const float *input, float *output, size_t sampleCount)
{
    const struct filter_section_coefficients *sections = (instance->kind == FILTER_KIND_MURMUR) ? filter_MurmurSections : filter_BPMSections;

    for(size_t sample = 0U; sample < sampleCount; sample++)
    {
        float value = input[sample];

        for(size_t section = 0U; section < FILTER_SECTION_COUNT; section++)
        {
            const struct filter_section_coefficients *coefficients = &sections[section];
            float *state = instance->sectionState[section];
            const float sectionOutput = ((coefficients->b0 * value) + state[0]);

            state[0] = ((coefficients->b1 * value) - (coefficients->a1 * sectionOutput) + state[1]);
            state[1] = ((coefficients->b2 * value) - (coefficients->a2 * sectionOutput));
            value = sectionOutput;
        }

        output[sample] = value;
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

/** @} */
