/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_COMMUNICATION
 * @{
 * @file
 * Implementation of the L2_COMMUNICATION module: Wi-Fi workflow, setup portal,
 * secure transport, Device registration and FHIR Observation delivery.
 */

#include "communication.h"

#include <errno.h>
#include <string.h>
#include <time.h>

#include <esp_attr.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/timeutil.h>

#include "fhir.h"
#include "portal.h"
#include "storage.h"
#include "wifi.h"

#define COMMUNICATION_THREAD_STACK_SIZE (4096)
#define COMMUNICATION_THREAD_PRIORITY   (10)

#define COMMUNICATION_STORED_CONNECT_ATTEMPTS     (4)
#define COMMUNICATION_PAGE_CONNECT_ATTEMPTS       (1)
#define COMMUNICATION_SCAN_ATTEMPTS               (4)
#define COMMUNICATION_SAVE_ATTEMPTS               (2)
#define COMMUNICATION_RETRY_DELAY_S               (5)
#define COMMUNICATION_CONNECT_TIMEOUT_S           (15)
#define COMMUNICATION_SCAN_TIMEOUT_S              (10)
#define COMMUNICATION_SETUP_INACTIVITY_TIMEOUT_S  (5 * 60)
#define COMMUNICATION_RESULT_DISPLAY_S            (10)
#define COMMUNICATION_CLOSE_NOTICE_DISPLAY_S      (2)
#define COMMUNICATION_CONNECTION_CHECK_INTERVAL_S (2 * 60)
#define COMMUNICATION_EVENT_CHECK_INTERVAL_MS     (200)

#define COMMUNICATION_NETWORK_RECORD "wifi/network"

#define COMMUNICATION_WORK_SCAN                 BIT(0)
#define COMMUNICATION_WORK_CONNECTION           BIT(1)
#define COMMUNICATION_WORK_PORTAL               BIT(2)
#define COMMUNICATION_WORK_DHCP                 BIT(3)
#define COMMUNICATION_WORK_HOTSPOT              BIT(4)
#define COMMUNICATION_WORK_TIME_SYNCHRONIZATION BIT(5)
#define COMMUNICATION_WORK_SECURE_CONNECTION    BIT(6)

#define COMMUNICATION_PUBLIC_NTP_SERVER                    "pool.ntp.org"
#define COMMUNICATION_TIME_UNCERTAINTY_BUDGET_MICROSECONDS (100000)
#define COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS      (45000000000ULL) /**< P25-MAPPING: 12.5 h. */
#define COMMUNICATION_SECURE_PREPARATION_TIMEOUT_S         (10)
#define COMMUNICATION_SECURE_RETRY_DELAY_S                 (60)
#define COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S           (5)

#define COMMUNICATION_REGISTRATION_TIMEOUT_S     (10)
#define COMMUNICATION_REGISTRATION_RETRY_DELAY_S (60)
#define COMMUNICATION_REGISTRATION_ATTEMPTS      (4)

#define COMMUNICATION_DELIVERY_ATTEMPTS           (4)
#define COMMUNICATION_DELIVERY_SETUP_TIMEOUT_MS   (3000)
#define COMMUNICATION_DELIVERY_RECEIPT_TIMEOUT_MS (1000)
#define COMMUNICATION_DELIVERY_RETRY_GAP_MS       (2000)
#define COMMUNICATION_DELIVERY_CLEANUP_RESERVE_MS (1000)

enum communication_state
{
    COMMUNICATION_STATE_RUNNING,
    COMMUNICATION_STATE_SETUP,
    COMMUNICATION_STATE_STOPPED,
    COMMUNICATION_STATE_OFFLINE,
};

enum communication_wait_target
{
    COMMUNICATION_WAIT_DELAY,
};

enum communication_server_profile_state
{
    COMMUNICATION_SERVER_PROFILE_MISSING,
    COMMUNICATION_SERVER_PROFILE_INVALID_IMAGE,
    COMMUNICATION_SERVER_PROFILE_INVALID_CONFIGURATION,
    COMMUNICATION_SERVER_PROFILE_CONFIGURED,
};

enum communication_setup_result
{
    COMMUNICATION_SETUP_RUNNING,
    COMMUNICATION_SETUP_CONNECTED,
    COMMUNICATION_SETUP_CANCELLED,
    COMMUNICATION_SETUP_FAILED,
    COMMUNICATION_SETUP_INTERRUPTED,
};

struct communication_work
{
    uint32_t bit;
    int (*stop)(void);
};

/* Work in the order it is stopped: network work first, then setup services. */
static const struct communication_work communication_WorkList[] = {
    {COMMUNICATION_WORK_TIME_SYNCHRONIZATION, wifi_cancelTimeSynchronization},
    {COMMUNICATION_WORK_SECURE_CONNECTION, wifi_cancelSecureConnection},
    {COMMUNICATION_WORK_SCAN, wifi_cancelScan},
    {COMMUNICATION_WORK_CONNECTION, wifi_disconnect},
    {COMMUNICATION_WORK_PORTAL, portal_stop},
    {COMMUNICATION_WORK_DHCP, wifi_stopDHCPServer},
    {COMMUNICATION_WORK_HOTSPOT, wifi_stopHotspot},
};

static communication_feedback_handler communication_FeedbackHandler;

K_THREAD_STACK_DEFINE(communication_Stack, COMMUNICATION_THREAD_STACK_SIZE);
K_SEM_DEFINE(communication_ControlChanged, 0, 1);

static struct k_thread communication_ThreadData;

/* Shared with L2_CONTROL; protected by communication_ControlLock. */
static struct k_spinlock communication_ControlLock;
static bool communication_ListeningIsRequested;
static bool communication_SetupIsRequested;
static enum communication_state communication_State;
static bool communication_WiFiIsConfigured;
static bool communication_DeliveryIsPossible;
static bool communication_DeliveryIsPending;
static struct communication_delivery communication_Delivery;
static char communication_DeliveryServerDeviceId[FHIR_SERVER_DEVICE_ID_SIZE];
static struct timespec communication_DeliveryUtcEnd;
static bool communication_DeliveryUtcEndIsFrozen;
static k_timepoint_t communication_DeliveryDeadline;
static enum communication_delivery_outcome communication_DeliveryOutcome;
static char communication_PublishedServerDeviceId[FHIR_SERVER_DEVICE_ID_SIZE];

/* Written only by the communication thread under communication_ControlLock; read by the thread without it. */
static struct applied_time_anchor communication_AppliedTimeAnchor;
static bool communication_AppliedTimeAnchorIsValid;

/* Used by the communication thread only. */
static bool communication_ListeningIsActive;
static uint32_t communication_PendingWork;
static struct wifi_network communication_StoredNetwork;
static bool communication_StoredNetworkIsValid;
static bool communication_CleanupFaultIsLatched;
static bool communication_BootJoinIsPending;
static int communication_BootAttemptsUsed;
static bool communication_RecoveryIsAllowed;
static struct portal_request communication_PageRequest;
static struct wifi_scan_entry communication_ScanList[WIFI_SCAN_LIST_SIZE];
static size_t communication_ScanCount;

static struct storage_server_profile communication_ServerProfile EXT_RAM_BSS_ATTR;
static enum communication_server_profile_state communication_ServerProfileState;
static struct wifi_secure_server communication_SecureServer;
static bool communication_TransportIsVerified;
static bool communication_SecureConnectionIsRetained;
static k_timepoint_t communication_SecureConnectionIdleDeadline;
static uint64_t communication_SecureConnectionAnchorLimitMicroseconds;
static k_timepoint_t communication_NextPreparationTime;
static bool communication_ServerConnectionFailureIsLatched;

static char communication_PhysicalIdentifier[WIFI_DEVICE_IDENTIFIER_SIZE];
static bool communication_RegistrationIsAvailable;
static bool communication_RegistrationIsReady;
static bool communication_RegistrationIsUnsaved;
static char communication_ServerDeviceId[FHIR_SERVER_DEVICE_ID_SIZE];
static k_timepoint_t communication_NextRegistrationTime;
static bool communication_RegistrationFailureIsLatched;
static int communication_RegistrationFailedAttempts;
static char communication_RequestBody[FHIR_OUTGOING_BODY_CAPACITY];
static char communication_RequestCondition[FHIR_OBSERVATION_CONDITION_SIZE];
static struct wifi_http_response communication_Response EXT_RAM_BSS_ATTR;
static uint8_t communication_RegistrationRecord[FHIR_REGISTRATION_RECORD_SIZE];
static bool communication_ObservationIsFrozen;
static size_t communication_RequestBodyLength;

LOG_MODULE_REGISTER(communication, LOG_LEVEL_INF);

static void communication_runSetup(void);
static void communication_prepareTransportInIdle(void);
static void communication_registerInIdle(void);

static void communication_reportFeedback(enum feedback_code code)
{
    if(communication_FeedbackHandler != NULL)
    {
        communication_FeedbackHandler(code);
    }
}

static void communication_updateListeningState(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    communication_ListeningIsActive = communication_ListeningIsRequested;
    k_spin_unlock(&communication_ControlLock, key);
}

static void communication_waitControlEvent(k_timeout_t timeout)
{
    (void)k_sem_take(&communication_ControlChanged, timeout);
    communication_updateListeningState();
}

static bool communication_isSetupRequested(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const bool isRequested = communication_SetupIsRequested;
    k_spin_unlock(&communication_ControlLock, key);
    return isRequested;
}

static void communication_setState(enum communication_state state)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    communication_State = state;
    if(state == COMMUNICATION_STATE_SETUP)
    {
        communication_SetupIsRequested = false;
    }
    k_spin_unlock(&communication_ControlLock, key);
}

static void communication_latchCleanupFault(void)
{
    const bool isNewlyLatched = !communication_CleanupFaultIsLatched;
    communication_CleanupFaultIsLatched = true;
    communication_RecoveryIsAllowed = false;
    communication_BootJoinIsPending = false;
    if(isNewlyLatched)
    {
        communication_reportFeedback(FEEDBACK_WIFI_CLEANUP_FAILURE);
    }
}

static void communication_publishDeliveryPrerequisites(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    communication_WiFiIsConfigured = communication_StoredNetworkIsValid;
    communication_DeliveryIsPossible = (communication_RegistrationIsReady && (communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED));
    (void)memcpy(communication_PublishedServerDeviceId, communication_ServerDeviceId, sizeof(communication_PublishedServerDeviceId));
    k_spin_unlock(&communication_ControlLock, key);
}

static k_timepoint_t communication_limitDeadline(k_timepoint_t deadline, k_timeout_t limit)
{
    const k_timepoint_t capped = sys_timepoint_calc(limit);
    return (sys_timepoint_cmp(capped, deadline) < 0) ? capped : deadline;
}

static k_timeout_t communication_getOperationWaitInterval(k_timepoint_t deadline)
{
    const k_timeout_t remaining = sys_timepoint_timeout(deadline);
    const k_timeout_t eventCheckInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);
    return (remaining.ticks > eventCheckInterval.ticks) ? eventCheckInterval : remaining;
}

static int communication_waitUntil(enum communication_wait_target target, k_timepoint_t deadline)
{
    if(target != COMMUNICATION_WAIT_DELAY)
    {
        return -EINVAL;
    }

    for(;;)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            return -ECANCELED;
        }
        if(sys_timepoint_expired(deadline))
        {
            return 0;
        }

        const k_timepoint_t forever = sys_timepoint_calc(K_FOREVER);
        const k_timeout_t timeout = (sys_timepoint_cmp(deadline, forever) == 0) ? K_FOREVER : K_TIMEOUT_ABS_TICKS(deadline.tick);
        /* An absolute timeout keeps the deadline if Start or preemption intervenes. */
        (void)k_sem_take(&communication_ControlChanged, timeout);
    }
}

static void communication_restartSecureConnectionIdleDeadline(void)
{
    communication_SecureConnectionIdleDeadline = sys_timepoint_calc(K_SECONDS(communication_ServerProfile.serverKeepAliveSeconds - COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S));
}

static k_timeout_t communication_getSecureConnectionRetainTimeout(void)
{
    const uint64_t nowMicroseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
    const uint64_t anchorRemainingMicroseconds = (nowMicroseconds < communication_SecureConnectionAnchorLimitMicroseconds) ? (communication_SecureConnectionAnchorLimitMicroseconds - nowMicroseconds) : 0U;
    const k_timeout_t untilAnchorLimit = K_MSEC((int64_t)(anchorRemainingMicroseconds / USEC_PER_MSEC));
    const k_timeout_t untilIdleDeadline = sys_timepoint_timeout(communication_SecureConnectionIdleDeadline);
    return (untilIdleDeadline.ticks < untilAnchorLimit.ticks) ? untilIdleDeadline : untilAnchorLimit;
}

static int communication_mapMeasurementEndTime(uint64_t measurementEndMonotonicMicroseconds, struct timespec *utcEnd)
{
    if(utcEnd == NULL)
    {
        return -EINVAL;
    }
    if(!communication_AppliedTimeAnchorIsValid)
    {
        return -ENODATA;
    }

    const uint64_t anchorMonotonic = communication_AppliedTimeAnchor.applied_monotonic_microseconds;
    const uint64_t distanceMicroseconds = (measurementEndMonotonicMicroseconds >= anchorMonotonic)
                                              ? (measurementEndMonotonicMicroseconds - anchorMonotonic)
                                              : (anchorMonotonic - measurementEndMonotonicMicroseconds);
    if(distanceMicroseconds > COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS)
    {
        return -ERANGE;
    }

    const int64_t deltaMicroseconds = (measurementEndMonotonicMicroseconds >= anchorMonotonic) ? (int64_t)distanceMicroseconds : -(int64_t)distanceMicroseconds;
    int64_t totalNanoseconds = (int64_t)communication_AppliedTimeAnchor.utc_fraction_nanoseconds + ((deltaMicroseconds % (int64_t)USEC_PER_SEC) * (int64_t)NSEC_PER_USEC);
    int64_t deltaSeconds = deltaMicroseconds / (int64_t)USEC_PER_SEC;

    if(totalNanoseconds < 0)
    {
        totalNanoseconds += (int64_t)NSEC_PER_SEC;
        deltaSeconds--;
    }
    else if(totalNanoseconds >= (int64_t)NSEC_PER_SEC)
    {
        totalNanoseconds -= (int64_t)NSEC_PER_SEC;
        deltaSeconds++;
    }

    if((deltaSeconds < 0) && ((uint64_t)(-deltaSeconds) > communication_AppliedTimeAnchor.utc_seconds))
    {
        return -ERANGE;
    }
    if((deltaSeconds >= 0) && (communication_AppliedTimeAnchor.utc_seconds > ((uint64_t)SYS_TIME_T_MAX - (uint64_t)deltaSeconds)))
    {
        return -ERANGE;
    }

    const uint64_t seconds = (deltaSeconds >= 0)
                                 ? (communication_AppliedTimeAnchor.utc_seconds + (uint64_t)deltaSeconds)
                                 : (communication_AppliedTimeAnchor.utc_seconds - (uint64_t)(-deltaSeconds));
    if(seconds > (uint64_t)SYS_TIME_T_MAX)
    {
        return -ERANGE;
    }

    utcEnd->tv_sec = (time_t)seconds;
    utcEnd->tv_nsec = (long)totalNanoseconds;
    return 0;
}

static void communication_stopWiFiWork(void)
{
    if(communication_CleanupFaultIsLatched)
    {
        return;
    }

    for(size_t index = 0U; index < ARRAY_SIZE(communication_WorkList); index++)
    {
        const struct communication_work *work = &communication_WorkList[index];
        if(((communication_PendingWork & work->bit) != 0U) && (work->stop() == 0))
        {
            communication_PendingWork &= ~work->bit;
        }
    }

    if(communication_PendingWork != 0U)
    {
        communication_latchCleanupFault();
        LOG_ERR("WIFI_CLEANUP_FAILURE; pending services 0x%x, network disabled until restart", communication_PendingWork);
    }
}

static int communication_waitAsyncWork(uint32_t workBit, k_timepoint_t deadline, int (*waitStep)(k_timeout_t timeout, void *context), void *context, int (*cancel)(void), const char *faultLabel)
{
    communication_PendingWork |= workBit;

    for(;;)
    {
        const int result = waitStep(communication_getOperationWaitInterval(deadline), context);
        communication_updateListeningState();

        if(result != -EAGAIN)
        {
            communication_PendingWork &= ~workBit;
            return result;
        }

        const bool isInterrupted = communication_ListeningIsActive;
        if(!isInterrupted && !sys_timepoint_expired(deadline))
        {
            continue;
        }

        const int cancelResult = cancel();
        if(cancelResult != 0)
        {
            communication_latchCleanupFault();
            LOG_ERR("WIFI_CLEANUP_FAILURE; %s cancel failed (%d), network disabled until restart", faultLabel, cancelResult);
            return cancelResult;
        }

        communication_PendingWork &= ~workBit;
        return isInterrupted ? -ECANCELED : -ETIMEDOUT;
    }
}

static int communication_cancelAndCloseSecureConnection(void)
{
    const int result = wifi_cancelSecureConnection();
    return (result == 0) ? wifi_closeSecureConnection() : result;
}

static int communication_waitTimeSynchronizationStep(k_timeout_t timeout, void *context)
{
    return wifi_waitForTimeSynchronization(context, timeout);
}

static int communication_waitSecureConnectStep(k_timeout_t timeout, void *context)
{
    return wifi_waitForSecureConnection(context, timeout);
}

static int communication_waitSecureExchangeStep(k_timeout_t timeout, void *context)
{
    ARG_UNUSED(context);
    return wifi_waitForSecureExchange(timeout);
}

static int communication_synchronizeTime(k_timepoint_t deadline)
{
    if(sys_timepoint_expired(deadline))
    {
        return -ETIMEDOUT;
    }

    communication_updateListeningState();
    if(communication_CleanupFaultIsLatched)
    {
        return -ENETDOWN;
    }
    if(communication_ListeningIsActive)
    {
        return -ECANCELED;
    }
    if(!wifi_isConnected())
    {
        return -ENOTCONN;
    }

    int result = wifi_startTimeSynchronization(COMMUNICATION_PUBLIC_NTP_SERVER);
    if(result != 0)
    {
        return result;
    }

    struct normalised_time sample = {0};
    result = communication_waitAsyncWork(COMMUNICATION_WORK_TIME_SYNCHRONIZATION, deadline, communication_waitTimeSynchronizationStep, &sample, wifi_cancelTimeSynchronization, "time synchronization");
    if(result != 0)
    {
        return result;
    }
    if(communication_ListeningIsActive)
    {
        return -ECANCELED;
    }
    if(sys_timepoint_expired(deadline))
    {
        return -ETIMEDOUT;
    }
    if(sample.estimated_uncertainty_microseconds > COMMUNICATION_TIME_UNCERTAINTY_BUDGET_MICROSECONDS)
    {
        return -ERANGE;
    }

    struct applied_time_anchor candidateAnchor = {0};
    result = wifi_applyTimeSynchronization(&sample, &candidateAnchor);
    if(result == 0)
    {
        k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
        communication_AppliedTimeAnchor = candidateAnchor;
        communication_AppliedTimeAnchorIsValid = true;
        k_spin_unlock(&communication_ControlLock, key);
    }

    return result;
}

static int communication_connectSecurely(k_timepoint_t deadline, enum wifi_secure_connection_cause *cause)
{
    int result = wifi_startSecureConnection(deadline);
    if(result != 0)
    {
        *cause = (result == -ENOENT) ? WIFI_SECURE_CONNECTION_CAUSE_CONFIGURATION : WIFI_SECURE_CONNECTION_CAUSE_NONE;
        return result;
    }

    result = communication_waitAsyncWork(COMMUNICATION_WORK_SECURE_CONNECTION, deadline, communication_waitSecureConnectStep, cause, communication_cancelAndCloseSecureConnection, "secure connection");
    if((result == -ECANCELED) && (*cause == WIFI_SECURE_CONNECTION_CAUSE_NONE))
    {
        *cause = WIFI_SECURE_CONNECTION_CAUSE_CANCELLED;
    }
    else if((result == -ETIMEDOUT) && (*cause == WIFI_SECURE_CONNECTION_CAUSE_NONE))
    {
        *cause = WIFI_SECURE_CONNECTION_CAUSE_TIMEOUT;
    }

    return result;
}

static int communication_prepareSecureConnection(k_timepoint_t deadline)
{
    communication_updateListeningState();

    if(communication_CleanupFaultIsLatched)
    {
        return -ENETDOWN;
    }
    if(communication_ListeningIsActive)
    {
        return -ECANCELED;
    }
    if(!wifi_isConnected())
    {
        return -ENOTCONN;
    }
    if(communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED)
    {
        return -ENOENT;
    }
    if(sys_timepoint_expired(deadline))
    {
        return -ETIMEDOUT;
    }

    communication_TransportIsVerified = false;

    if(communication_SecureConnectionIsRetained)
    {
        const int closeResult = wifi_closeSecureConnection();
        if(closeResult != 0)
        {
            communication_latchCleanupFault();
            LOG_ERR("WIFI_CLEANUP_FAILURE; retained secure connection close failed (%d), network disabled until restart", closeResult);
            return closeResult;
        }
        communication_SecureConnectionIsRetained = false;
    }

    int result = communication_synchronizeTime(deadline);
    if(result != 0)
    {
        if(result != -ECANCELED)
        {
            LOG_WRN("Server connection: time synchronization failed (%d)", result);
        }
        return result;
    }

    LOG_DBG("Time synchronized: %llu.%03u s UTC, uncertainty %u us",
            (unsigned long long)communication_AppliedTimeAnchor.utc_seconds,
            (unsigned int)(communication_AppliedTimeAnchor.utc_fraction_nanoseconds / NSEC_PER_MSEC),
            communication_AppliedTimeAnchor.estimated_uncertainty_microseconds);

    const uint64_t anchorAgeMicroseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks()) - communication_AppliedTimeAnchor.applied_monotonic_microseconds;
    const int64_t utcSeconds = (int64_t)(communication_AppliedTimeAnchor.utc_seconds + (anchorAgeMicroseconds / USEC_PER_SEC));
    if((utcSeconds < communication_SecureServer.validFromUtcSeconds) || (utcSeconds > communication_SecureServer.validUntilUtcSeconds))
    {
        LOG_WRN("Server connection: certificate not valid at UTC %lld s, valid from %lld s until %lld s",
                (long long)utcSeconds,
                (long long)communication_SecureServer.validFromUtcSeconds,
                (long long)communication_SecureServer.validUntilUtcSeconds);
        return -EACCES;
    }

    enum wifi_secure_connection_cause cause = WIFI_SECURE_CONNECTION_CAUSE_NONE;
    result = communication_connectSecurely(deadline, &cause);
    if(result == 0)
    {
        communication_TransportIsVerified = true;
        communication_SecureConnectionIsRetained = true;
        communication_SecureConnectionAnchorLimitMicroseconds = communication_AppliedTimeAnchor.applied_monotonic_microseconds + COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS;
        communication_restartSecureConnectionIdleDeadline();
    }
    else if(result != -ECANCELED)
    {
        LOG_WRN("Server connection: TLS setup failed (%d, cause %d)", result, (int)cause);
    }

    return result;
}

static int communication_exchange(const struct wifi_http_request *request, k_timepoint_t deadline)
{
    int result = wifi_startSecureExchange(request, &communication_Response, deadline);
    if(result == -ENOTCONN)
    {
        communication_SecureConnectionIsRetained = false;
    }
    if(result != 0)
    {
        return result;
    }

    result = communication_waitAsyncWork(COMMUNICATION_WORK_SECURE_CONNECTION, deadline, communication_waitSecureExchangeStep, NULL, communication_cancelAndCloseSecureConnection, "secure exchange");
    if(result == 0)
    {
        communication_SecureConnectionIsRetained = communication_Response.keepsConnection;
        if(communication_SecureConnectionIsRetained)
        {
            communication_restartSecureConnectionIdleDeadline();
        }
    }
    else if(!communication_CleanupFaultIsLatched)
    {
        communication_SecureConnectionIsRetained = false;
    }

    return result;
}

static void communication_prepareTransportInIdle(void)
{
    communication_updateListeningState();

    if((communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED) || !wifi_isConnected() || communication_ListeningIsActive || communication_CleanupFaultIsLatched || communication_TransportIsVerified || !sys_timepoint_expired(communication_NextPreparationTime))
    {
        return;
    }

    const int result = communication_prepareSecureConnection(sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_PREPARATION_TIMEOUT_S)));
    if(result == 0)
    {
        communication_ServerConnectionFailureIsLatched = false;
        LOG_INF("Server connection verified");
        return;
    }
    if(communication_CleanupFaultIsLatched)
    {
        return;
    }

    communication_NextPreparationTime = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_RETRY_DELAY_S));
    if((result != -ECANCELED) && !communication_ServerConnectionFailureIsLatched)
    {
        communication_ServerConnectionFailureIsLatched = true;
        LOG_ERR("SERVER_CONNECTION_FAILURE (%d); retry in %d s, offline listening stays available", result, COMMUNICATION_SECURE_RETRY_DELAY_S);
        communication_reportFeedback(FEEDBACK_SERVER_CONNECTION_FAILURE);
    }
}

static void communication_closeIdleSecureConnection(void)
{
    if(!communication_SecureConnectionIsRetained || communication_ListeningIsActive || !K_TIMEOUT_EQ(communication_getSecureConnectionRetainTimeout(), K_NO_WAIT))
    {
        return;
    }

    const int result = wifi_closeSecureConnection();
    if(result == 0)
    {
        communication_SecureConnectionIsRetained = false;
    }
    else
    {
        communication_latchCleanupFault();
        LOG_ERR("WIFI_CLEANUP_FAILURE; idle secure connection close failed (%d), network disabled until restart", result);
    }
}

static int communication_postDeviceRegistration(k_timepoint_t deadline)
{
    struct wifi_http_request request = {.resourcePath = "Device", .condition = communication_RequestCondition, .body = communication_RequestBody, .bodyLength = 0U};
    size_t conditionLength = 0U;
    int result = 0;

    if(!communication_SecureConnectionIsRetained || K_TIMEOUT_EQ(communication_getSecureConnectionRetainTimeout(), K_NO_WAIT))
    {
        result = communication_prepareSecureConnection(deadline);
    }
    if(result == 0)
    {
        result = fhir_buildDeviceRegistration(communication_PhysicalIdentifier, communication_RequestBody, sizeof(communication_RequestBody), &request.bodyLength);
    }
    if(result == 0)
    {
        result = fhir_buildDeviceRegistrationCondition(communication_PhysicalIdentifier, communication_RequestCondition, sizeof(communication_RequestCondition), &conditionLength);
    }
    if(result == 0)
    {
        result = communication_exchange(&request, deadline);
    }

    /* Rebuild a stale retained connection once; conditional POST is idempotent. */
    if(result == -ENOTCONN)
    {
        result = communication_prepareSecureConnection(deadline);
        if(result == 0)
        {
            result = communication_exchange(&request, deadline);
        }
    }
    if(result != 0)
    {
        return result;
    }

    const struct fhir_response response = {
        .status = communication_Response.status,
        .location = communication_Response.hasLocation ? communication_Response.location : NULL,
        .body = communication_Response.bodyHasOverflowed ? NULL : communication_Response.body,
        .bodyLength = communication_Response.bodyHasOverflowed ? 0U : communication_Response.bodyLength,
    };
    enum fhir_response_cause cause = FHIR_RESPONSE_CAUSE_NONE;
    if(fhir_parseDeviceRegistration(&response, communication_ServerProfile.baseUrl, communication_PhysicalIdentifier, communication_ServerDeviceId, sizeof(communication_ServerDeviceId), &cause) != 0)
    {
        LOG_WRN("Device registration: response %u not accepted (cause %d)", (unsigned int)communication_Response.status, (int)cause);
        return -EBADMSG;
    }

    return 0;
}

static int communication_registerDevice(k_timepoint_t deadline)
{
    int result = communication_RegistrationIsUnsaved ? 0 : communication_postDeviceRegistration(deadline);
    if(result != 0)
    {
        return result;
    }

    result = fhir_encodeRegistrationRecord(communication_ServerProfile.baseUrl, communication_PhysicalIdentifier, communication_ServerDeviceId, communication_RegistrationRecord, sizeof(communication_RegistrationRecord));
    if(result == 0)
    {
        result = storage_write(FHIR_REGISTRATION_RECORD_NAME, communication_RegistrationRecord, sizeof(communication_RegistrationRecord));
    }

    communication_RegistrationIsUnsaved = (result != 0);
    if(communication_RegistrationIsUnsaved)
    {
        LOG_WRN("Device registration: record save failed (%d)", result);
        return result;
    }

    communication_RegistrationIsReady = true;
    communication_publishDeliveryPrerequisites();
    LOG_INF("Device registration ready: Device/%s", communication_ServerDeviceId);
    return 0;
}

static void communication_registerInIdle(void)
{
    communication_updateListeningState();

    if((communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED) || !wifi_isConnected() || !communication_TransportIsVerified || communication_ListeningIsActive || communication_CleanupFaultIsLatched || !communication_RegistrationIsAvailable || communication_RegistrationIsReady || !sys_timepoint_expired(communication_NextRegistrationTime))
    {
        return;
    }

    const int result = communication_registerDevice(sys_timepoint_calc(K_SECONDS(COMMUNICATION_REGISTRATION_TIMEOUT_S)));
    if(result == 0)
    {
        communication_RegistrationFailureIsLatched = false;
        return;
    }
    if(communication_CleanupFaultIsLatched)
    {
        return;
    }

    if(result != -ECANCELED)
    {
        communication_RegistrationFailedAttempts++;
    }

    const int retryDelayDoublings = (communication_RegistrationFailedAttempts > 1) ? (communication_RegistrationFailedAttempts - 1) : 0;
    const int retryDelaySeconds = COMMUNICATION_REGISTRATION_RETRY_DELAY_S << retryDelayDoublings;
    communication_NextRegistrationTime = sys_timepoint_calc(K_SECONDS(retryDelaySeconds));

    if(!communication_TransportIsVerified)
    {
        communication_NextPreparationTime = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_RETRY_DELAY_S));
    }

    const bool isFailureEpisodeNew = !communication_RegistrationFailureIsLatched;
    if(communication_RegistrationFailedAttempts >= COMMUNICATION_REGISTRATION_ATTEMPTS)
    {
        communication_RegistrationIsAvailable = false;
        communication_RegistrationFailureIsLatched = true;
        LOG_ERR("Device registration failed %d times (%d); registration unavailable until restart", communication_RegistrationFailedAttempts, result);
    }
    else if((result != -ECANCELED) && isFailureEpisodeNew)
    {
        communication_RegistrationFailureIsLatched = true;
        LOG_ERR("DEVICE_REGISTRATION_FAILURE (%d); retry in %d s, offline listening stays available", result, retryDelaySeconds);
    }

    if(isFailureEpisodeNew && communication_RegistrationFailureIsLatched)
    {
        communication_reportFeedback(FEEDBACK_DEVICE_REGISTRATION_FAILURE);
    }
}

static int communication_freezeObservation(void)
{
    if(communication_ObservationIsFrozen)
    {
        return 0;
    }

    if(!communication_DeliveryUtcEndIsFrozen)
    {
        communication_DeliveryUtcEndIsFrozen = (communication_mapMeasurementEndTime(communication_Delivery.measurementEndMonotonicMicroseconds, &communication_DeliveryUtcEnd) == 0);
    }
    if(!communication_DeliveryUtcEndIsFrozen)
    {
        return -ENODATA;
    }

    const struct fhir_observation observation = {
        .serverDeviceId = communication_DeliveryServerDeviceId,
        .measurementEndUtcSeconds = (uint64_t)communication_DeliveryUtcEnd.tv_sec,
        .measurementEndUtcMilliseconds = (uint16_t)(communication_DeliveryUtcEnd.tv_nsec / (long)NSEC_PER_MSEC),
        .patientReference = NULL,
        .kind = (communication_Delivery.kind == COMMUNICATION_DELIVERY_POOR_SIGNAL) ? FHIR_OBSERVATION_KIND_POOR_SIGNAL : FHIR_OBSERVATION_KIND_HEART_RATE,
        .heartRateScaled = communication_Delivery.heartRateScaled,
        .heartRateDecimalPlaces = communication_Delivery.heartRateDecimalPlaces,
    };

    size_t conditionLength = 0U;
    int result = fhir_buildObservation(&observation, communication_RequestBody, sizeof(communication_RequestBody), &communication_RequestBodyLength);
    if(result == 0)
    {
        result = fhir_buildObservationCondition(&observation, communication_RequestCondition, sizeof(communication_RequestCondition), &conditionLength);
    }

    communication_ObservationIsFrozen = (result == 0);
    return result;
}

static int communication_attemptDelivery(k_timepoint_t deadline)
{
    if(communication_CleanupFaultIsLatched || (communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED))
    {
        (void)communication_freezeObservation();
        return -EPERM;
    }

    int setupResult = 0;
    if(!communication_SecureConnectionIsRetained || K_TIMEOUT_EQ(communication_getSecureConnectionRetainTimeout(), K_NO_WAIT))
    {
        setupResult = communication_prepareSecureConnection(communication_limitDeadline(deadline, K_MSEC(COMMUNICATION_DELIVERY_SETUP_TIMEOUT_MS)));
    }

    /* Freeze after setup, since its SNTP exchange may supply the first qualifying anchor. */
    const int freezeResult = communication_freezeObservation();
    if(setupResult != 0)
    {
        const bool isTerminal = ((setupResult == -EACCES) || (setupResult == -ENOENT) || (setupResult == -ECANCELED) || communication_CleanupFaultIsLatched);
        return isTerminal ? -EPERM : -EAGAIN;
    }
    if(freezeResult != 0)
    {
        return -ENODATA;
    }

    const struct wifi_http_request request = {
        .resourcePath = "Observation",
        .condition = communication_RequestCondition,
        .body = communication_RequestBody,
        .bodyLength = communication_RequestBodyLength,
    };
    const int exchangeResult = communication_exchange(&request, communication_limitDeadline(deadline, K_MSEC(COMMUNICATION_DELIVERY_RECEIPT_TIMEOUT_MS)));

    int result = -EAGAIN;
    if(exchangeResult == -ENOTCONN)
    {
        result = -ENOTCONN;
    }
    else if((exchangeResult == -ECANCELED) || communication_CleanupFaultIsLatched)
    {
        result = -EPERM;
    }
    else if(exchangeResult == 0)
    {
        const enum fhir_response_cause cause = fhir_classifyStatus(communication_Response.status);
        if(cause == FHIR_RESPONSE_CAUSE_NONE)
        {
            return 0;
        }
        result = (cause == FHIR_RESPONSE_CAUSE_SERVER_ERROR) ? -EAGAIN : -EPERM;
    }

    LOG_WRN("Observation attempt failed (exchange %d, status %u)", exchangeResult, (unsigned int)communication_Response.status);
    return result;
}

static void communication_runDelivery(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const bool isPending = communication_DeliveryIsPending;
    const k_timepoint_t deadline = communication_DeliveryDeadline;
    k_spin_unlock(&communication_ControlLock, key);

    if(!isPending)
    {
        return;
    }

    const k_timeout_t reserve = K_MSEC(COMMUNICATION_DELIVERY_CLEANUP_RESERVE_MS);
    const k_timepoint_t forever = sys_timepoint_calc(K_FOREVER);
    const uint64_t reserveTicks = (uint64_t)reserve.ticks;
    const k_timepoint_t end = {.tick = ((sys_timepoint_cmp(deadline, forever) < 0) && (deadline.tick > reserveTicks)) ? (deadline.tick - reserveTicks) : 0U};
    const k_timeout_t gap = K_MSEC(COMMUNICATION_DELIVERY_RETRY_GAP_MS);

    communication_ObservationIsFrozen = false;
    (void)communication_freezeObservation();

    int attempts = 0;
    int result = -EAGAIN;
    bool isStaleConnectionReplaced = false;

    for(;;)
    {
        if(sys_timepoint_expired(end))
        {
            result = -ETIMEDOUT;
            break;
        }
        if(communication_ListeningIsActive)
        {
            result = -ECANCELED;
            break;
        }

        result = communication_attemptDelivery(end);
        if((result == -ENOTCONN) && !isStaleConnectionReplaced)
        {
            isStaleConnectionReplaced = true;
            continue;
        }

        attempts++;
        if((result == 0) || (result == -EPERM) || (attempts >= COMMUNICATION_DELIVERY_ATTEMPTS) || (sys_timepoint_timeout(end).ticks <= gap.ticks))
        {
            break;
        }
        if(communication_waitUntil(COMMUNICATION_WAIT_DELAY, communication_limitDeadline(end, gap)) != 0)
        {
            break;
        }
    }

    enum communication_delivery_outcome outcome = COMMUNICATION_DELIVERY_FAILED;
    if(result == 0)
    {
        outcome = COMMUNICATION_DELIVERY_DELIVERED;
        LOG_INF("Observation delivered: %s (status %u)", communication_Response.location, (unsigned int)communication_Response.status);
    }
    else if(!communication_ObservationIsFrozen)
    {
        outcome = COMMUNICATION_DELIVERY_NO_CLOCK;
        LOG_ERR("SERVER_CONNECTION_FAILURE (%d); no clock for the measurement end, result not sent", result);
    }
    else
    {
        LOG_ERR("DELIVERY_FAILURE (%d) after %d attempts", result, attempts);
    }

    if(!communication_TransportIsVerified)
    {
        communication_NextPreparationTime = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_RETRY_DELAY_S));
    }

    key = k_spin_lock(&communication_ControlLock);
    communication_DeliveryOutcome = outcome;
    communication_DeliveryIsPending = false;
    k_spin_unlock(&communication_ControlLock, key);
}

static k_timeout_t communication_timeUntilTransportDuty(k_timeout_t limit)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const bool isDeliveryPending = communication_DeliveryIsPending;
    k_spin_unlock(&communication_ControlLock, key);

    if(isDeliveryPending)
    {
        return K_NO_WAIT;
    }

    k_timeout_t timeout = limit;
    if(communication_SecureConnectionIsRetained)
    {
        const k_timeout_t untilClose = communication_getSecureConnectionRetainTimeout();
        if(untilClose.ticks < timeout.ticks)
        {
            timeout = untilClose;
        }
    }

    if((communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && wifi_isConnected())
    {
        if(!communication_TransportIsVerified)
        {
            const k_timeout_t untilPreparation = sys_timepoint_timeout(communication_NextPreparationTime);
            if(untilPreparation.ticks < timeout.ticks)
            {
                timeout = untilPreparation;
            }
        }
        else if(communication_RegistrationIsAvailable && !communication_RegistrationIsReady)
        {
            const k_timeout_t untilRegistration = sys_timepoint_timeout(communication_NextRegistrationTime);
            if(untilRegistration.ticks < timeout.ticks)
            {
                timeout = untilRegistration;
            }
        }
    }

    return timeout;
}

static int communication_tryConnect(const struct wifi_network *network)
{
    int result = wifi_connect(network);
    if(result != 0)
    {
        return result;
    }

    communication_PendingWork |= COMMUNICATION_WORK_CONNECTION;
    const k_timepoint_t deadline = sys_timepoint_calc(K_SECONDS(COMMUNICATION_CONNECT_TIMEOUT_S));

    for(;;)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            result = -ECANCELED;
            break;
        }
        result = wifi_waitForConnection(K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS));
        if(result != -EAGAIN)
        {
            break;
        }
        if(sys_timepoint_expired(deadline))
        {
            result = -ETIMEDOUT;
            break;
        }
    }

    const int cleanup = (result != 0) ? wifi_disconnect() : 0;
    if(cleanup == 0)
    {
        communication_PendingWork &= ~COMMUNICATION_WORK_CONNECTION;
        return result;
    }

    return cleanup;
}

static int communication_connectToNetwork(const struct wifi_network *network, int attempts)
{
    int result = -ETIMEDOUT;

    for(int attempt = 1; attempt <= attempts; attempt++)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            return -ECANCELED;
        }

        if(communication_BootJoinIsPending)
        {
            communication_BootAttemptsUsed++;
        }

        result = communication_tryConnect(network);
        if(result == 0)
        {
            char address[WIFI_ADDRESS_SIZE];
            communication_RecoveryIsAllowed = true;
            if(wifi_getAddress(address, sizeof(address)) == 0)
            {
                LOG_DBG("Wi-Fi address %s", address);
            }
            return 0;
        }
        if(result == -ECANCELED)
        {
            return -ECANCELED;
        }

        LOG_WRN("Connect attempt %d/%d failed (%d)", attempt, attempts, result);
        if(((communication_PendingWork & COMMUNICATION_WORK_CONNECTION) != 0U) || (attempt >= attempts))
        {
            return result;
        }
        if(communication_waitUntil(COMMUNICATION_WAIT_DELAY, sys_timepoint_calc(K_SECONDS(COMMUNICATION_RETRY_DELAY_S))) != 0)
        {
            return -ECANCELED;
        }
    }

    return result;
}

static int communication_tryScan(void)
{
    int result = wifi_startScan();
    if(result != 0)
    {
        return result;
    }

    communication_PendingWork |= COMMUNICATION_WORK_SCAN;
    const k_timepoint_t deadline = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SCAN_TIMEOUT_S));

    for(;;)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            result = -ECANCELED;
            break;
        }
        result = wifi_waitForScanResult(communication_ScanList, WIFI_SCAN_LIST_SIZE, K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS));
        if(result >= 0)
        {
            communication_ScanCount = (size_t)result;
            result = 0;
            break;
        }
        if(result != -EAGAIN)
        {
            break;
        }
        if(sys_timepoint_expired(deadline))
        {
            result = -ETIMEDOUT;
            break;
        }
    }

    const int cleanup = ((result == -ECANCELED) || (result == -ETIMEDOUT)) ? wifi_cancelScan() : 0;
    if(cleanup == 0)
    {
        communication_PendingWork &= ~COMMUNICATION_WORK_SCAN;
        return result;
    }

    return cleanup;
}

static int communication_scanNetworks(void)
{
    int result = -ETIMEDOUT;

    for(int attempt = 1; attempt <= COMMUNICATION_SCAN_ATTEMPTS; attempt++)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            return -ECANCELED;
        }

        result = communication_tryScan();
        if(result == 0)
        {
            portal_setNetworks(communication_ScanList, communication_ScanCount);
            return 0;
        }
        if(result == -ECANCELED)
        {
            return -ECANCELED;
        }

        LOG_WRN("Scan attempt %d/%d failed (%d)", attempt, COMMUNICATION_SCAN_ATTEMPTS, result);
        if(((communication_PendingWork & COMMUNICATION_WORK_SCAN) != 0U) || (attempt >= COMMUNICATION_SCAN_ATTEMPTS))
        {
            return result;
        }
        if(communication_waitUntil(COMMUNICATION_WAIT_DELAY, sys_timepoint_calc(K_SECONDS(COMMUNICATION_RETRY_DELAY_S))) != 0)
        {
            return -ECANCELED;
        }
    }

    return result;
}

static void communication_saveNetwork(const struct wifi_network *network)
{
    int result = 0;
    for(int attempt = 1; attempt <= COMMUNICATION_SAVE_ATTEMPTS; attempt++)
    {
        result = storage_write(COMMUNICATION_NETWORK_RECORD, network, sizeof(*network));
        if(result == 0)
        {
            break;
        }
        LOG_WRN("Save attempt %d/%d failed (%d)", attempt, COMMUNICATION_SAVE_ATTEMPTS, result);
    }

    char address[WIFI_ADDRESS_SIZE];
    (void)wifi_getAddress(address, sizeof(address));
    portal_setAddress(address);

    if(result == 0)
    {
        LOG_DBG("Wi-Fi setup: joined and saved");
        communication_reportFeedback(FEEDBACK_WIFI_CONNECTED);
        portal_setStatus(PORTAL_STATUS_CONNECTED, 0);
    }
    else
    {
        LOG_ERR("WIFI_SETTINGS_SAVE_FAILURE (%d); network not saved", result);
        communication_reportFeedback(FEEDBACK_WIFI_SETTINGS_SAVE_FAILURE);
        portal_setStatus(PORTAL_STATUS_SAVE_FAILED, result);
    }

    communication_StoredNetwork = *network;
    communication_StoredNetworkIsValid = true;
    communication_RecoveryIsAllowed = true;
    communication_publishDeliveryPrerequisites();
}

static int communication_handleConnectRequest(void)
{
    struct wifi_network *network = &communication_PageRequest.network;
    if(!wifi_isValidNetwork(network))
    {
        portal_setStatus(PORTAL_STATUS_CONNECT_FAILED, -EINVAL);
        (void)memset(network->password, 0, sizeof(network->password));
        return -EINVAL;
    }

    LOG_DBG("Wi-Fi setup: joining \"%s\"", network->name);
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);
    portal_setStatus(PORTAL_STATUS_CONNECTING, 0);

    const int result = communication_connectToNetwork(network, COMMUNICATION_PAGE_CONNECT_ATTEMPTS);
    if(result == 0)
    {
        communication_saveNetwork(network);
    }
    else
    {
        while(portal_waitForRequest(&communication_PageRequest, K_NO_WAIT) == 0)
        {
            (void)memset(communication_PageRequest.network.password, 0, sizeof(communication_PageRequest.network.password));
        }

        if(result != -ECANCELED)
        {
            LOG_WRN("Wi-Fi setup: join failed (%d)", result);
            communication_reportFeedback(FEEDBACK_PORTAL_OPEN);
            portal_setStatus(PORTAL_STATUS_CONNECT_FAILED, result);
        }
    }

    (void)memset(network->password, 0, sizeof(network->password));

    if(result == 0)
    {
        (void)communication_waitUntil(COMMUNICATION_WAIT_DELAY, sys_timepoint_calc(K_SECONDS(COMMUNICATION_RESULT_DISPLAY_S)));
    }

    return result;
}

static enum communication_setup_result communication_handlePageRequest(int *error)
{
    enum communication_setup_result outcome = COMMUNICATION_SETUP_RUNNING;
    int result = 0;

    switch(communication_PageRequest.type)
    {
    case PORTAL_REQUEST_CANCEL:
        return COMMUNICATION_SETUP_CANCELLED;

    case PORTAL_REQUEST_ACTIVITY:
        return COMMUNICATION_SETUP_RUNNING;

    case PORTAL_REQUEST_RESCAN:
        portal_setStatus(PORTAL_STATUS_SCANNING, 0);
        result = communication_scanNetworks();
        if(result == 0)
        {
            portal_setStatus(PORTAL_STATUS_SELECTING, 0);
        }
        break;

    case PORTAL_REQUEST_CONNECT:
        result = communication_handleConnectRequest();
        if(result == 0)
        {
            return COMMUNICATION_SETUP_CONNECTED;
        }
        if(result != -ECANCELED)
        {
            result = communication_scanNetworks();
        }
        break;

    default:
        return COMMUNICATION_SETUP_RUNNING;
    }

    if(result == -ECANCELED)
    {
        return COMMUNICATION_SETUP_INTERRUPTED;
    }
    if(result != 0)
    {
        *error = result;
        outcome = COMMUNICATION_SETUP_FAILED;
    }

    return outcome;
}

static enum communication_setup_result communication_servePage(int *error)
{
    k_timepoint_t idleDeadline = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SETUP_INACTIVITY_TIMEOUT_S));
    enum communication_setup_result outcome = COMMUNICATION_SETUP_RUNNING;
    *error = 0;

    while(outcome == COMMUNICATION_SETUP_RUNNING)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            return COMMUNICATION_SETUP_INTERRUPTED;
        }
        if(sys_timepoint_expired(idleDeadline))
        {
            LOG_DBG("Wi-Fi setup: no activity for 5 min");
            return COMMUNICATION_SETUP_CANCELLED;
        }
        if(portal_waitForRequest(&communication_PageRequest, K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS)) == 0)
        {
            outcome = communication_handlePageRequest(error);
            idleDeadline = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SETUP_INACTIVITY_TIMEOUT_S));
        }
    }

    return outcome;
}

static int communication_openSetup(void)
{
    static const struct
    {
        uint32_t bit;
        int (*start)(void);
    } services[] = {
        {COMMUNICATION_WORK_HOTSPOT, wifi_startHotspot},
        {COMMUNICATION_WORK_DHCP, wifi_startDHCPServer},
        {COMMUNICATION_WORK_PORTAL, portal_start},
    };

    portal_setStatus(PORTAL_STATUS_SELECTING, 0);

    int result = 0;
    for(size_t index = 0U; (result == 0) && (index < ARRAY_SIZE(services)); index++)
    {
        communication_waitControlEvent(K_NO_WAIT);
        if(communication_ListeningIsActive)
        {
            return -ECANCELED;
        }
        /* Set before start so a partly started service is stopped too. */
        communication_PendingWork |= services[index].bit;
        result = services[index].start();
    }

    if(result == 0)
    {
        LOG_INF("Wi-Fi setup open: join the hotspot and open http://%s", WIFI_HOTSPOT_ADDRESS);
        communication_reportFeedback(FEEDBACK_PORTAL_OPEN);
    }
    else
    {
        LOG_ERR("HOTSPOT_START_FAILURE (%d); hold the button 2 s to retry", result);
        communication_reportFeedback(FEEDBACK_HOTSPOT_START_FAILURE);
    }

    return result;
}

static void communication_runSetup(void)
{
    communication_BootJoinIsPending = false;
    communication_setState(COMMUNICATION_STATE_SETUP);
    LOG_DBG("Wi-Fi setup: scanning");
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);

    int result = communication_scanNetworks();
    if((result != 0) && (result != -ECANCELED))
    {
        LOG_ERR("SCAN_FAILURE (%d); hold the button 2 s to retry", result);
        communication_reportFeedback(FEEDBACK_SCAN_FAILURE);
    }

    if(result == 0)
    {
        result = communication_openSetup();
    }

    if(result == 0)
    {
        int error = 0;
        const enum communication_setup_result outcome = communication_servePage(&error);

        if(outcome == COMMUNICATION_SETUP_FAILED)
        {
            LOG_ERR("SCAN_FAILURE (%d); closing setup, hold the button 2 s to retry", error);
            communication_reportFeedback(FEEDBACK_SCAN_FAILURE);
        }

        portal_setStatus(PORTAL_STATUS_CLOSING, error);
        if((outcome == COMMUNICATION_SETUP_CANCELLED) || (outcome == COMMUNICATION_SETUP_FAILED))
        {
            (void)communication_waitUntil(COMMUNICATION_WAIT_DELAY, sys_timepoint_calc(K_SECONDS(COMMUNICATION_CLOSE_NOTICE_DISPLAY_S)));
        }

        communication_stopWiFiWork();
        LOG_DBG("Wi-Fi setup closed (%d)", outcome);
        communication_reportFeedback(FEEDBACK_NONE);

        if(outcome == COMMUNICATION_SETUP_CONNECTED)
        {
            communication_prepareTransportInIdle();
            communication_registerInIdle();
        }
    }
    else
    {
        portal_setStatus(PORTAL_STATUS_CLOSING, result);
        communication_stopWiFiWork();
    }

    communication_setState(COMMUNICATION_STATE_RUNNING);
}

static void communication_recoverConnection(void)
{
    if(communication_CleanupFaultIsLatched || communication_ListeningIsActive || communication_isSetupRequested())
    {
        return;
    }

    if(communication_BootJoinIsPending)
    {
        (void)communication_waitUntil(COMMUNICATION_WAIT_DELAY, sys_timepoint_calc(K_SECONDS(COMMUNICATION_RETRY_DELAY_S)));
        const int result = communication_ListeningIsActive
                               ? -ECANCELED
                               : communication_connectToNetwork(&communication_StoredNetwork, COMMUNICATION_STORED_CONNECT_ATTEMPTS - communication_BootAttemptsUsed);
        communication_BootJoinIsPending = (result == -ECANCELED);

        if(result == 0)
        {
            LOG_INF("Wi-Fi connected");
            communication_reportFeedback(FEEDBACK_WIFI_CONNECTED);
            communication_prepareTransportInIdle();
            communication_registerInIdle();
        }
        else if(result != -ECANCELED)
        {
            communication_RecoveryIsAllowed = false;
            LOG_ERR("JOIN_FAILURE (%d); hold the button 2 s for setup", result);
            communication_reportFeedback(FEEDBACK_JOIN_FAILURE);
        }
        return;
    }

    if(!communication_RecoveryIsAllowed || !communication_StoredNetworkIsValid || wifi_isConnected())
    {
        return;
    }

    LOG_WRN("Wi-Fi link lost; reconnecting");
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);

    const int result = communication_connectToNetwork(&communication_StoredNetwork, COMMUNICATION_STORED_CONNECT_ATTEMPTS);
    if(result == 0)
    {
        LOG_INF("Wi-Fi reconnected");
        communication_reportFeedback(FEEDBACK_WIFI_CONNECTED);
    }
    else if(result != -ECANCELED)
    {
        LOG_ERR("RECONNECT_FAILURE (%d); opening setup", result);
        communication_reportFeedback(FEEDBACK_RECONNECT_FAILURE);
        communication_RecoveryIsAllowed = false;
        communication_runSetup();
    }
}

static void communication_loadServerProfile(void)
{
    const int result = storage_readServerProfile(&communication_ServerProfile);
    if(result == -ENOENT)
    {
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_MISSING;
        LOG_WRN("Secure transport unavailable: no server profile image");
        return;
    }
    if(result != 0)
    {
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_INVALID_IMAGE;
        LOG_ERR("Secure transport unavailable: invalid server profile image (%d)", result);
        return;
    }
    if(communication_ServerProfile.serverKeepAliveSeconds <= (uint32_t)COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S)
    {
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_INVALID_CONFIGURATION;
        LOG_ERR("Secure transport unavailable: invalid configuration, server keep-alive %u s must exceed %d s",
                communication_ServerProfile.serverKeepAliveSeconds,
                COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S);
        return;
    }

    const int configurationResult = wifi_configureSecureServer(communication_ServerProfile.baseUrl,
                                                               communication_ServerProfile.certificate,
                                                               communication_ServerProfile.certificateLength + 1U,
                                                               &communication_SecureServer);
    if(configurationResult != 0)
    {
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_INVALID_CONFIGURATION;
        LOG_ERR("Secure transport unavailable: invalid configuration, endpoint or certificate rejected (%d)", configurationResult);
        return;
    }

    communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_CONFIGURED;
    LOG_INF("Server %s configured", communication_ServerProfile.baseUrl);
}

static void communication_loadRegistration(void)
{
    if(communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED)
    {
        return;
    }

    const int identityResult = wifi_getDeviceIdentifier(communication_PhysicalIdentifier, sizeof(communication_PhysicalIdentifier));
    const int readResult = (identityResult == 0) ? storage_read(FHIR_REGISTRATION_RECORD_NAME, communication_RegistrationRecord, sizeof(communication_RegistrationRecord)) : 0;

    communication_RegistrationIsAvailable = ((identityResult == 0) && ((readResult == 0) || (readResult == -ENOENT) || (readResult == -EINVAL)));
    if(!communication_RegistrationIsAvailable)
    {
        communication_RegistrationFailureIsLatched = true;
        LOG_ERR("DEVICE_REGISTRATION_FAILURE (%d); registration unavailable until restart", (identityResult != 0) ? identityResult : readResult);
        communication_reportFeedback(FEEDBACK_DEVICE_REGISTRATION_FAILURE);
        return;
    }
    if(readResult != 0)
    {
        LOG_DBG("Device registration needed: no usable stored record (%d)", readResult);
        return;
    }

    const int decodeResult = fhir_decodeRegistrationRecord(communication_RegistrationRecord,
                                                           sizeof(communication_RegistrationRecord),
                                                           communication_ServerProfile.baseUrl,
                                                           communication_PhysicalIdentifier,
                                                           communication_ServerDeviceId,
                                                           sizeof(communication_ServerDeviceId));
    communication_RegistrationIsReady = (decodeResult == 0);
    communication_publishDeliveryPrerequisites();

    if(communication_RegistrationIsReady)
    {
        LOG_INF("Device registration ready: Device/%s", communication_ServerDeviceId);
    }
    else
    {
        LOG_WRN("Device registration needed: stored record unusable (%d)", decodeResult);
    }
}

static void communication_connectAtBoot(void)
{
    int result = storage_read(COMMUNICATION_NETWORK_RECORD, &communication_StoredNetwork, sizeof(communication_StoredNetwork));
    if((result == 0) && !wifi_isValidNetwork(&communication_StoredNetwork))
    {
        result = -EINVAL;
    }

    if(result != 0)
    {
        (void)memset(&communication_StoredNetwork, 0, sizeof(communication_StoredNetwork));
        communication_StoredNetworkIsValid = false;
        communication_publishDeliveryPrerequisites();
        if(result != -ENOENT)
        {
            LOG_ERR("Stored Wi-Fi network load failed (%d)", result);
        }
        LOG_INF("No stored Wi-Fi network; opening setup");
        communication_runSetup();
        return;
    }

    communication_StoredNetworkIsValid = true;
    communication_publishDeliveryPrerequisites();
    LOG_DBG("Connecting to \"%s\"", communication_StoredNetwork.name);
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);

    communication_BootJoinIsPending = true;
    communication_BootAttemptsUsed = 0;
    result = communication_connectToNetwork(&communication_StoredNetwork, COMMUNICATION_STORED_CONNECT_ATTEMPTS);
    communication_BootJoinIsPending = (result == -ECANCELED);

    if(result == 0)
    {
        LOG_INF("Wi-Fi connected");
        communication_reportFeedback(FEEDBACK_WIFI_CONNECTED);
        communication_prepareTransportInIdle();
        communication_registerInIdle();
    }
    else if(result == -ECANCELED)
    {
        communication_RecoveryIsAllowed = false;
    }
    else
    {
        LOG_ERR("JOIN_FAILURE (%d); hold the button 2 s for setup", result);
        communication_reportFeedback(FEEDBACK_JOIN_FAILURE);
    }
}

static void communication_runIdleCycle(void)
{
    communication_waitControlEvent(K_NO_WAIT);
    communication_stopWiFiWork();
    communication_runDelivery();

    if(communication_ListeningIsActive)
    {
        k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
        communication_State = communication_ListeningIsRequested ? COMMUNICATION_STATE_STOPPED : COMMUNICATION_STATE_RUNNING;
        k_spin_unlock(&communication_ControlLock, key);

        communication_waitControlEvent(K_FOREVER);
        if(!communication_ListeningIsActive)
        {
            communication_runDelivery();
            communication_recoverConnection();
        }
        return;
    }

    if(communication_CleanupFaultIsLatched)
    {
        communication_waitControlEvent(K_FOREVER);
        return;
    }
    if(communication_isSetupRequested())
    {
        communication_runSetup();
        return;
    }
    if(communication_BootJoinIsPending)
    {
        communication_recoverConnection();
        return;
    }

    communication_waitControlEvent(communication_timeUntilTransportDuty(K_SECONDS(COMMUNICATION_CONNECTION_CHECK_INTERVAL_S)));
    if(!communication_ListeningIsActive)
    {
        communication_runDelivery();
        communication_recoverConnection();
        communication_closeIdleSecureConnection();
        communication_prepareTransportInIdle();
        communication_registerInIdle();
    }
}

static void communication_thread(void *arg1, void *arg2, void *arg3)
{
    ARG_UNUSED(arg1);
    ARG_UNUSED(arg2);
    ARG_UNUSED(arg3);

    (void)storage_init();

    const int result = wifi_init();
    if(result != 0)
    {
        LOG_ERR("Wi-Fi init failed (%d); device stays offline", result);
        communication_setState(COMMUNICATION_STATE_OFFLINE);
        return;
    }

    communication_loadServerProfile();
    communication_loadRegistration();
    communication_connectAtBoot();

    for(;;)
    {
        communication_runIdleCycle();
    }
}

void communication_init(void)
{
    (void)k_thread_create(&communication_ThreadData,
                          communication_Stack,
                          K_THREAD_STACK_SIZEOF(communication_Stack),
                          communication_thread,
                          NULL,
                          NULL,
                          NULL,
                          COMMUNICATION_THREAD_PRIORITY,
                          0,
                          K_FOREVER);
    (void)k_thread_name_set(&communication_ThreadData, "communication");
    k_thread_start(&communication_ThreadData);
}

void communication_setFeedbackHandler(communication_feedback_handler handler)
{
    communication_FeedbackHandler = handler;
}

int communication_postEvent(enum communication_event event)
{
    int result = 0;
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);

    switch(event)
    {
    case COMMUNICATION_EVENT_LISTENING_STARTED:
        communication_ListeningIsRequested = true;
        communication_SetupIsRequested = false;
        break;

    case COMMUNICATION_EVENT_LISTENING_STOPPED:
        communication_ListeningIsRequested = false;
        break;

    case COMMUNICATION_EVENT_SETUP_REQUESTED:
        if(!communication_ListeningIsRequested && (communication_State != COMMUNICATION_STATE_SETUP))
        {
            communication_SetupIsRequested = true;
        }
        break;

    default:
        result = -EINVAL;
        break;
    }

    if((result == 0) && (event != COMMUNICATION_EVENT_SETUP_REQUESTED) && (communication_State == COMMUNICATION_STATE_STOPPED))
    {
        communication_State = COMMUNICATION_STATE_RUNNING;
    }

    k_spin_unlock(&communication_ControlLock, key);

    if(result == 0)
    {
        k_sem_give(&communication_ControlChanged);
    }

    return result;
}

int communication_waitForWiFiStop(k_timeout_t timeout)
{
    const k_timepoint_t deadline = sys_timepoint_calc(timeout);

    for(;;)
    {
        k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
        const bool isStopped = communication_ListeningIsRequested &&
                               ((communication_State == COMMUNICATION_STATE_STOPPED) || (communication_State == COMMUNICATION_STATE_OFFLINE));
        k_spin_unlock(&communication_ControlLock, key);

        if(isStopped)
        {
            return 0;
        }
        if(sys_timepoint_expired(deadline))
        {
            return -EAGAIN;
        }

        k_timeout_t remaining = sys_timepoint_timeout(deadline);
        const k_timeout_t eventCheckInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);
        if(K_TIMEOUT_EQ(remaining, K_FOREVER) || (remaining.ticks > eventCheckInterval.ticks))
        {
            remaining = eventCheckInterval;
        }
        (void)k_sleep(remaining);
    }
}

int communication_submitDelivery(const struct communication_delivery *delivery, k_timepoint_t deadline)
{
    if((delivery == NULL) || ((delivery->kind != COMMUNICATION_DELIVERY_HEART_RATE) && (delivery->kind != COMMUNICATION_DELIVERY_POOR_SIGNAL)))
    {
        return -EINVAL;
    }
    if((delivery->kind == COMMUNICATION_DELIVERY_HEART_RATE) && ((delivery->heartRateScaled == 0U) || (delivery->heartRateDecimalPlaces > FHIR_HEART_RATE_DECIMAL_PLACES_MAX)))
    {
        return -EINVAL;
    }

    int result = 0;
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);

    if(communication_DeliveryIsPending)
    {
        result = -EBUSY;
    }
    else if(!communication_WiFiIsConfigured)
    {
        result = -ENOENT;
    }
    else if(!communication_DeliveryIsPossible)
    {
        result = -ENODEV;
    }
    else
    {
        communication_Delivery = *delivery;
        (void)memcpy(communication_DeliveryServerDeviceId, communication_PublishedServerDeviceId, sizeof(communication_DeliveryServerDeviceId));
        communication_DeliveryUtcEndIsFrozen = (communication_mapMeasurementEndTime(delivery->measurementEndMonotonicMicroseconds, &communication_DeliveryUtcEnd) == 0);
        communication_DeliveryDeadline = deadline;
        communication_DeliveryIsPending = true;
        communication_DeliveryOutcome = COMMUNICATION_DELIVERY_PENDING;
        communication_ListeningIsRequested = false;

        if(communication_State == COMMUNICATION_STATE_STOPPED)
        {
            communication_State = COMMUNICATION_STATE_RUNNING;
        }
    }

    k_spin_unlock(&communication_ControlLock, key);

    if(result == 0)
    {
        k_sem_give(&communication_ControlChanged);
    }
    else if(result == -ENODEV)
    {
        LOG_ERR("DELIVERY_NOT_POSSIBLE; no saved Device registration or no valid server profile");
    }

    return result;
}

enum communication_delivery_outcome communication_getDeliveryOutcome(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const enum communication_delivery_outcome outcome = communication_DeliveryOutcome;
    k_spin_unlock(&communication_ControlLock, key);
    return outcome;
}

/** @} */
