/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_FHIR FHIR
 * @{
 * @file
 * Pure C library for FHIR R4 Device registration, Observation serialization,
 * response validation, status classification and registration record encoding (P13, P27).
 */

#ifndef L1_FHIR_H
#define L1_FHIR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FHIR_DEVICE_IDENTIFIER_SYSTEM             "urn:stethoscope:device"
#define FHIR_PHYSICAL_IDENTIFIER_PREFIX           "stetho-"
#define FHIR_PHYSICAL_IDENTIFIER_SIZE             (sizeof(FHIR_PHYSICAL_IDENTIFIER_PREFIX "AABBCCDDEEFF"))
#define FHIR_OUTGOING_BODY_CAPACITY               (2048)
#define FHIR_DEVICE_REGISTRATION_CONDITION_PREFIX "identifier=urn%3Astethoscope%3Adevice|"
#define FHIR_DEVICE_REGISTRATION_CONDITION_SIZE \
    (sizeof(FHIR_DEVICE_REGISTRATION_CONDITION_PREFIX FHIR_PHYSICAL_IDENTIFIER_PREFIX "AABBCCDDEEFF"))

#define FHIR_MEASUREMENT_IDENTIFIER_SYSTEM "urn:stethoscope:measurement"
#define FHIR_SERVER_DEVICE_ID_MAX_LENGTH   (64)
#define FHIR_SERVER_DEVICE_ID_SIZE         (FHIR_SERVER_DEVICE_ID_MAX_LENGTH + 1)
#define FHIR_HEART_RATE_DECIMAL_PLACES_MAX (9)

#define FHIR_REGISTRATION_RECORD_NAME    "fhir/device-registration"
#define FHIR_REGISTRATION_RECORD_VERSION (1U)
#define FHIR_BASE_URL_MAX_LENGTH         (256U)
#define FHIR_BASE_URL_SIZE               (FHIR_BASE_URL_MAX_LENGTH + 1U)
#define FHIR_REGISTRATION_RECORD_SIZE    (1U + FHIR_BASE_URL_SIZE + FHIR_PHYSICAL_IDENTIFIER_SIZE + FHIR_SERVER_DEVICE_ID_SIZE)

#define FHIR_OBSERVATION_CONDITION_PREFIX "identifier=urn%3Astethoscope%3Ameasurement|"
#define FHIR_OBSERVATION_CONDITION_SIZE \
    ((sizeof(FHIR_OBSERVATION_CONDITION_PREFIX) + FHIR_SERVER_DEVICE_ID_MAX_LENGTH + sizeof("%3A2026-10-23T12%3A00%3A00.000Z")) - 1U)

/** Kind of a finalized heart-rate result. */
enum fhir_observation_kind
{
    FHIR_OBSERVATION_KIND_HEART_RATE,  /**< Valid BPM: valueQuantity in /min. */
    FHIR_OBSERVATION_KIND_POOR_SIGNAL, /**< REQ-08: no value, dataAbsentReason "error". */
};

/** Frozen content of one Observation; identical inputs always serialize identically. */
struct fhir_observation
{
    const char *serverDeviceId;             /**< Persisted logical Device id (1-64 of A-Z a-z 0-9 '-' '.'); borrowed. */
    uint64_t measurementEndUtcSeconds;      /**< Frozen measurement end, UTC seconds since 1970 (<= year 9999). */
    uint16_t measurementEndUtcMilliseconds; /**< Millisecond part of the frozen end, 0-999. */
    const char *patientReference;           /**< Optional nonempty subject reference; NULL omits subject; borrowed. */
    enum fhir_observation_kind kind;        /**< Selects valueQuantity or dataAbsentReason. */
    uint32_t heartRateScaled;               /**< HEART_RATE only: BPM * 10^heartRateDecimalPlaces, > 0. */
    uint8_t heartRateDecimalPlaces;         /**< HEART_RATE only: 0 to FHIR_HEART_RATE_DECIMAL_PLACES_MAX. */
};

/** Outcome class of a FHIR conditional-create response. */
enum fhir_response_cause
{
    FHIR_RESPONSE_CAUSE_NONE,                   /**< 201 or 200 with valid content. */
    FHIR_RESPONSE_CAUSE_SERVER_ERROR,           /**< 5xx other than 501; retryable under P13. */
    FHIR_RESPONSE_CAUSE_MULTIPLE_MATCHES,       /**< 412: condition matched several resources; terminal. */
    FHIR_RESPONSE_CAUSE_UNSUPPORTED,            /**< 501: conditional create unsupported; terminal. */
    FHIR_RESPONSE_CAUSE_REJECTED,               /**< Any other non-success status; terminal. */
    FHIR_RESPONSE_CAUSE_INVALID_REPRESENTATION, /**< 201/200 with missing, malformed or wrong Location/body. */
};

/** One complete, bounded HTTP response. */
struct fhir_response
{
    uint16_t status;      /**< HTTP status code. */
    const char *location; /**< NUL-terminated Location header value, or NULL; borrowed. */
    const char *body;     /**< Body bytes (not NUL-terminated), or NULL when bodyLength is 0; borrowed. */
    size_t bodyLength;    /**< Complete body length in bytes. */
};

/** @brief Serialize the conditional-create JSON body for Device registration. Returns 0, -EINVAL, or -ENOSPC. */
int fhir_buildDeviceRegistration(const char *physicalIdentifier, char *body, size_t capacity, size_t *length);

/** @brief Build the If-None-Exist header value for Device registration. Returns 0, -EINVAL, or -ENOSPC. */
int fhir_buildDeviceRegistrationCondition(const char *physicalIdentifier, char *condition, size_t capacity, size_t *length);

/** @brief Serialize one frozen result as a FHIR R4 Observation JSON body. Returns 0, -EINVAL, or -ENOSPC. */
int fhir_buildObservation(const struct fhir_observation *observation, char *body, size_t capacity, size_t *length);

/** @brief Build the If-None-Exist header value for an Observation. Returns 0, -EINVAL, or -ENOSPC. */
int fhir_buildObservationCondition(const struct fhir_observation *observation, char *condition, size_t capacity, size_t *length);

/** @brief Validate a Device conditional-create response and extract its logical id. Returns 0, -EBADMSG, or -EINVAL. */
int fhir_parseDeviceRegistration(const struct fhir_response *response, const char *baseUrl, const char *physicalIdentifier, char *serverDeviceId, size_t capacity, enum fhir_response_cause *cause);

/** @brief Map an HTTP status code to its P13 outcome class. */
enum fhir_response_cause fhir_classifyStatus(uint16_t status);

/** @brief Encode a version-1 registration record binding baseUrl, physicalIdentifier and serverDeviceId. Returns 0 or -EINVAL. */
int fhir_encodeRegistrationRecord(const char *baseUrl, const char *physicalIdentifier, const char *serverDeviceId, uint8_t *record, size_t capacity);

/** @brief Decode a stored registration record and verify its binding. Returns 0, -EBADMSG, -ESTALE, or -EINVAL. */
int fhir_decodeRegistrationRecord(const uint8_t *record, size_t size, const char *baseUrl, const char *physicalIdentifier, char *serverDeviceId, size_t capacity);

#endif /* L1_FHIR_H */

/** @} */
