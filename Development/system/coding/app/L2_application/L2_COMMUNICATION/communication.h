/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L2_COMMUNICATION COMMUNICATION
 * @{
 * @file
 * L2 communication: Wi-Fi connection, setup portal, Device registration
 * and FHIR Observation delivery over L1_WIFI (P13, REQ-08, REQ-13).
 */

#ifndef L2_COMMUNICATION_H
#define L2_COMMUNICATION_H

#include <stdint.h>

#include <zephyr/kernel.h>

#include "feedback.h"

/** Kind of a finalized result that is delivered. */
enum communication_delivery_kind
{
    COMMUNICATION_DELIVERY_HEART_RATE,  /**< Valid BPM value. */
    COMMUNICATION_DELIVERY_POOR_SIGNAL, /**< Invalid BPM: error report without a value (REQ-08). */
};

/** One finalized result; copied and frozen on admission. */
struct communication_delivery
{
    uint64_t measurementEndMonotonicMicroseconds; /**< Kernel timestamp of the end of the aggregate interval. */
    enum communication_delivery_kind kind;        /**< Value or error report. */
    uint32_t heartRateScaled;                     /**< BPM times 10^heartRateDecimalPlaces; heart rate only. */
    uint8_t heartRateDecimalPlaces;               /**< Declared precision, 0 to 9; heart rate only. */
};

/** Outcome of the latest delivery job. */
enum communication_delivery_outcome
{
    COMMUNICATION_DELIVERY_NONE,      /**< No job admitted since boot. */
    COMMUNICATION_DELIVERY_PENDING,   /**< The job runs under P13. */
    COMMUNICATION_DELIVERY_DELIVERED, /**< 201 or 200 receipt. */
    COMMUNICATION_DELIVERY_FAILED,    /**< DELIVERY_FAILURE: terminal outcome or exhausted attempts or deadline. */
    COMMUNICATION_DELIVERY_NO_CLOCK,  /**< SERVER_CONNECTION_FAILURE: no qualifying clock anchor by the deadline. */
};

/** @brief Receives Wi-Fi workflow and server feedback on the communication thread. */
typedef void (*communication_feedback_handler)(enum feedback_code code);

/** Event from L2_CONTROL to the communication thread. */
enum communication_event
{
    COMMUNICATION_EVENT_SETUP_REQUESTED,   /**< 2 s button hold: open Wi-Fi setup (Idle only). */
    COMMUNICATION_EVENT_LISTENING_STARTED, /**< Listening starts: end setup, no Wi-Fi work. */
    COMMUNICATION_EVENT_LISTENING_STOPPED, /**< Listening stopped: back in Idle. */
};

/** @brief Register the receiver of Wi-Fi workflow feedback. Call before communication_init(). */
void communication_setFeedbackHandler(communication_feedback_handler handler);

/** @brief Initialize the communication module, including L1_WIFI. */
void communication_init(void);

/** @brief Post an event from L2_CONTROL to the communication thread (non-blocking). Returns 0 or -EINVAL. */
int communication_postEvent(enum communication_event event);

/** @brief Wait until Wi-Fi work has stopped after LISTENING_STARTED. Returns 0 or -EAGAIN on timeout. */
int communication_waitForWiFiStop(k_timeout_t timeout);

/** @brief Admit one finalized result for delivery under P13 without waiting. Returns 0, -ENOENT, -ENODEV, -EBUSY, or -EINVAL. */
int communication_submitDelivery(const struct communication_delivery *delivery, k_timepoint_t deadline);

/** @brief Report the outcome of the latest delivery job (PENDING until the job ends). */
enum communication_delivery_outcome communication_getDeliveryOutcome(void);

#endif /* L2_COMMUNICATION_H */

/** @} */
