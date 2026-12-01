/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_FILTER
 * @{
 * @file
 * Generated coefficient tables of the L1_FILTER module. Private to L1_FILTER;
 * filter_coefficients.c defines them.
 */

#ifndef L1_FILTER_COEFFICIENTS_H
#define L1_FILTER_COEFFICIENTS_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "filter.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Coefficients of one second-order section, normalised to a0 = 1. */
struct filter_section_coefficients
{
    float b0; /**< Weight of the input. */
    float b1; /**< Weight of the input one sample back. */
    float b2; /**< Weight of the input two samples back. */
    float a1; /**< Feedback of the output one sample back. */
    float a2; /**< Feedback of the output two samples back. */
};

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

extern const struct filter_section_coefficients filter_MurmurSections[]; /**< Murmur filter, including the make-up gain and peaks. */
extern const struct filter_section_coefficients filter_BPMSections[];    /**< BPM filter, high-pass section first. */
extern const float filter_EnvelopeCoefficient;                           /**< Step of each one-pole envelope low-pass. */

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTION PROTOTYPES                                          */
/***********************************************************************/

#endif /* L1_FILTER_COEFFICIENTS_H */

/** @} */
