/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_CONTROL
 * @{
 * @file
 * Delivery decision at the end of Analysing and indication of the delivery outcome
 * (design/cross-module.md, state entry/process/exit; P13 in design/COMMUNICATION/parameters.md).
 * Private to L2_CONTROL; pure C without kernel access.
 */

#ifndef L2_CONTROL_DELIVERY_POLICY_H
#define L2_CONTROL_DELIVERY_POLICY_H

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdbool.h>
#include <stdint.h>

#include "audio.h"
#include "communication.h"
#include "feedback.h"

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
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTION PROTOTYPES                                          */
/***********************************************************************/

/**
 * @brief Build the delivery of a finalized session outcome.
 *
 * A valid result becomes a heart rate to 0.1 BPM (P07); an invalid result becomes an error
 * report without a numeric value (REQ-08). A cancelled session has nothing to deliver.
 *
 * @param[in]  outcome                              Session outcome of L2_AUDIO.
 * @param[in]  measurementEndMonotonicMicroseconds  Kernel timestamp of the end of the session.
 * @param[out] delivery                             Delivery for communication_submitDelivery(); unchanged without one.
 *
 * @return True if the outcome has a delivery.
 */
bool control_buildDelivery(const struct audio_session_outcome *outcome, uint64_t measurementEndMonotonicMicroseconds, struct communication_delivery *delivery);

/**
 * @brief Error to latch for the result of communication_submitDelivery().
 *
 * Admission and unconfigured Wi-Fi need no error; every other refusal loses the result,
 * which DELIVERY_NOT_POSSIBLE shows.
 *
 * @param[in] submissionResult Return value of communication_submitDelivery().
 *
 * @return FEEDBACK_DELIVERY_NOT_POSSIBLE or FEEDBACK_NONE.
 */
enum feedback_code control_getSubmissionError(int submissionResult);

/**
 * @brief Catalogue code that shows the outcome of the delivery job.
 *
 * @param[in] outcome Outcome from communication_getDeliveryOutcome().
 *
 * @return FEEDBACK_DELIVERY_RECEIVED, FEEDBACK_DELIVERY_FAILURE, FEEDBACK_SERVER_CONNECTION_FAILURE
 *         for a job without a clock for its measurement end, or FEEDBACK_NONE while the job runs.
 */
enum feedback_code control_getDeliveryOutcomeFeedback(enum communication_delivery_outcome outcome);

#endif /* L2_CONTROL_DELIVERY_POLICY_H */

/** @} */
