/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_CONTROL
 * @{
 * @file
 * Implementation of the delivery policy of the L2_CONTROL module.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "control_delivery_policy.h"

#include <errno.h>

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define CONTROL_HEART_RATE_DECIMAL_PLACES (1U)    /**< P07: the median is given to 0.1 BPM. */
#define CONTROL_HEART_RATE_SCALE          (10.0f) /**< 10 to the power of CONTROL_HEART_RATE_DECIMAL_PLACES. */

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

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

bool control_buildDelivery(const struct audio_session_outcome *outcome, uint64_t measurementEndMonotonicMicroseconds, struct communication_delivery *delivery)
{
    bool hasDelivery = false;

    switch(outcome->kind)
    {
    case AUDIO_SESSION_OUTCOME_VALID:
        delivery->measurementEndMonotonicMicroseconds = measurementEndMonotonicMicroseconds;
        delivery->kind = COMMUNICATION_DELIVERY_HEART_RATE;
        delivery->heartRateScaled = (uint32_t)((outcome->beatsPerMinute * CONTROL_HEART_RATE_SCALE) + 0.5f);
        delivery->heartRateDecimalPlaces = CONTROL_HEART_RATE_DECIMAL_PLACES;
        hasDelivery = true;
        break;

    case AUDIO_SESSION_OUTCOME_INVALID:
        delivery->measurementEndMonotonicMicroseconds = measurementEndMonotonicMicroseconds;
        delivery->kind = COMMUNICATION_DELIVERY_POOR_SIGNAL;
        delivery->heartRateScaled = 0U;
        delivery->heartRateDecimalPlaces = 0U;
        hasDelivery = true;
        break;

    case AUDIO_SESSION_OUTCOME_CANCELLED:
    default:
        hasDelivery = false;
        break;
    }

    return hasDelivery;
}

enum feedback_code control_getSubmissionError(int submissionResult)
{
    enum feedback_code error = FEEDBACK_DELIVERY_NOT_POSSIBLE;

    if((submissionResult == 0) || (submissionResult == -ENOENT))
    {
        error = FEEDBACK_NONE;
    }

    return error;
}

enum feedback_code control_getDeliveryOutcomeFeedback(enum communication_delivery_outcome outcome)
{
    enum feedback_code feedback = FEEDBACK_NONE;

    switch(outcome)
    {
    case COMMUNICATION_DELIVERY_DELIVERED:
        feedback = FEEDBACK_DELIVERY_RECEIVED;
        break;

    case COMMUNICATION_DELIVERY_FAILED:
        feedback = FEEDBACK_DELIVERY_FAILURE;
        break;

    case COMMUNICATION_DELIVERY_NO_CLOCK:
        feedback = FEEDBACK_SERVER_CONNECTION_FAILURE;
        break;

    case COMMUNICATION_DELIVERY_NONE:
    case COMMUNICATION_DELIVERY_PENDING:
    default:
        feedback = FEEDBACK_NONE;
        break;
    }

    return feedback;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

/** @} */
