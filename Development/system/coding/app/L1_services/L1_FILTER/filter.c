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

#include "filter_coefficients.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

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
 * @brief Select the coefficient table of a kind.
 *
 * @param[in] kind Band filter.
 *
 * @return First of the FILTER_SECTION_COUNT sections of the kind.
 */
static const struct filter_section_coefficients *filter_getSections(enum filter_kind kind);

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
    for(size_t section = 0U; section < FILTER_SECTION_COUNT; section++)
    {
        for(size_t value = 0U; value < FILTER_SECTION_STATE_SIZE; value++)
        {
            instance->sectionState[section][value] = 0.0f;
        }
    }
}

void filter_processBlock(struct filter_instance *instance, const float *input, float *output, size_t sampleCount)
{
    const struct filter_section_coefficients *sections = filter_getSections(instance->kind);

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

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static const struct filter_section_coefficients *filter_getSections(enum filter_kind kind)
{
    const struct filter_section_coefficients *sections = filter_BPMSections;

    if(kind == FILTER_KIND_MURMUR)
    {
        sections = filter_MurmurSections;
    }
    else
    {
        sections = filter_BPMSections;
    }

    return sections;
}

/** @} */
