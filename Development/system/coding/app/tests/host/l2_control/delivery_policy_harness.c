/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/* Host harness for the delivery policy of L2_CONTROL.
 *
 *   build <kind> <beatsPerMinute> <endMicroseconds>   kind 0 cancelled, 1 valid, 2 invalid; prints
 *                                                     "none" or "delivery <kind> <scaled> <places> <end>"
 *   submission <result>                               prints the name of the catalogue code to latch
 *   outcome <outcome>                                 prints the name of the catalogue code that shows the outcome
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "control_delivery_policy.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

/** Value of a delivery field that the policy must overwrite. */
#define HARNESS_UNSET_FIELD (0xA5U)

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

static int harness_build(char **arguments);
static const char *harness_getFeedbackName(enum feedback_code code);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

int main(int argumentCount, char **arguments)
{
    int result = 2;

    if((argumentCount == 5) && (strcmp(arguments[1], "build") == 0))
    {
        result = harness_build(&arguments[2]);
    }
    else if((argumentCount == 3) && (strcmp(arguments[1], "submission") == 0))
    {
        printf("%s\n", harness_getFeedbackName(control_getSubmissionError(atoi(arguments[2]))));
        result = 0;
    }
    else if((argumentCount == 3) && (strcmp(arguments[1], "outcome") == 0))
    {
        printf("%s\n", harness_getFeedbackName(control_getDeliveryOutcomeFeedback((enum communication_delivery_outcome)atoi(arguments[2]))));
        result = 0;
    }
    else
    {
        fprintf(stderr, "unknown command\n");
    }

    return result;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static int harness_build(char **arguments)
{
    const struct audio_session_outcome outcome = {
        .sessionIdentity = 1U,
        .kind = (enum audio_session_outcome_kind)atoi(arguments[0]),
        .beatsPerMinute = strtof(arguments[1], NULL),
        .reason = BPM_REASON_NONE,
        .sessionLengthSamples = 240000U,
        .coveredSamples = 240000U,
    };
    struct communication_delivery delivery;

    (void)memset(&delivery, HARNESS_UNSET_FIELD, sizeof(delivery));

    const bool hasDelivery = control_buildDelivery(&outcome, strtoull(arguments[2], NULL, 10), &delivery);

    if(hasDelivery)
    {
        printf("delivery %d %" PRIu32 " %u %" PRIu64 "\n",
               (int)delivery.kind,
               delivery.heartRateScaled,
               (unsigned int)delivery.heartRateDecimalPlaces,
               delivery.measurementEndMonotonicMicroseconds);
    }
    else
    {
        printf("none\n");
    }

    return 0;
}

static const char *harness_getFeedbackName(enum feedback_code code)
{
    const char *name = "OTHER";

    switch(code)
    {
    case FEEDBACK_NONE:
        name = "NONE";
        break;

    case FEEDBACK_DELIVERY_RECEIVED:
        name = "DELIVERY_RECEIVED";
        break;

    case FEEDBACK_DELIVERY_FAILURE:
        name = "DELIVERY_FAILURE";
        break;

    case FEEDBACK_DELIVERY_NOT_POSSIBLE:
        name = "DELIVERY_NOT_POSSIBLE";
        break;

    case FEEDBACK_SERVER_CONNECTION_FAILURE:
        name = "SERVER_CONNECTION_FAILURE";
        break;

    default:
        name = "OTHER";
        break;
    }

    return name;
}
