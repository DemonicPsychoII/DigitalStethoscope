/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_COMMUNICATION
 * @{
 * @file
 * Implementation of the L2_COMMUNICATION module: the Wi-Fi workflow thread.
 *
 * Workflow (setup-state.puml, setup-flow.puml and link-recovery.puml in
 * architecture/COMMUNICATION/puml/):
 * - Boot: read the server profile image once (design/STORAGE/server-profile.md).
 *   Without a valid image, secure transport stays unavailable with a
 *   configuration cause; Wi-Fi setup and offline listening are unaffected.
 *   Then join the stored network. Without a stored network, run setup.
 *   If all join attempts fail, wait for a button hold.
 * - Setup: scan, then open the hotspot, the DHCP server and the page.
 *   - Connect: one join attempt. On success, save the network and show the
 *     result. On failure, show the cause and scan again.
 *   - Rescan: scan again with the hotspot open.
 *   - Cancel, or no page activity: show a notice, then close.
 *   - If all scan attempts fail, setup closes with the cause.
 * - Idle: a button hold runs setup. Check the link at intervals. If it is
 *   lost, join again and run setup if all attempts fail.
 *   With a valid server profile, prepare a verified TLS connection,
 *   beginning with SNTP, and again after a failure
 *   (design/COMMUNICATION/secure-transport.md). The retained connection is
 *   closed before the server keep-alive ends, or once its clock anchor
 *   no longer qualifies.
 * - Listening: no Wi-Fi work, but a connected station stays connected.
 *   All waits run in short intervals, so a Start is seen quickly.
 *
 * Parameters: P13 and P23 in design/COMMUNICATION/parameters.md, P25 in
 * design/COMMUNICATION/time-synchronization.md, P26 in
 * design/COMMUNICATION/secure-transport.md and P27 in
 * design/COMMUNICATION/server-communication.md. Requirements (REQ-nn):
 * requirements/system-requirements.md.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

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

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define COMMUNICATION_THREAD_STACK_SIZE (4096) /**< Size of the communication thread stack. */
#define COMMUNICATION_THREAD_PRIORITY   (10)   /**< Priority of the communication thread. */

#define COMMUNICATION_STORED_CONNECT_ATTEMPTS     (4)      /**< Join attempts at boot and after a link loss. */
#define COMMUNICATION_PAGE_CONNECT_ATTEMPTS       (1)      /**< Join attempts for a Connect from the page. */
#define COMMUNICATION_SCAN_ATTEMPTS               (4)      /**< Scan attempts in total. */
#define COMMUNICATION_SAVE_ATTEMPTS               (2)      /**< Save attempts for the joined network. */
#define COMMUNICATION_RETRY_DELAY_S               (5)      /**< Delay after a failed attempt. */
#define COMMUNICATION_CONNECT_TIMEOUT_S           (15)     /**< Longest wait for one join. */
#define COMMUNICATION_SCAN_TIMEOUT_S              (10)     /**< Longest wait for one scan. */
#define COMMUNICATION_SETUP_INACTIVITY_TIMEOUT_S  (5 * 60) /**< Setup closes after this time without page activity. */
#define COMMUNICATION_RESULT_DISPLAY_S            (10)     /**< Time the page shows the join result. */
#define COMMUNICATION_CLOSE_NOTICE_DISPLAY_S      (2)      /**< Time the page shows the closing notice. */
#define COMMUNICATION_CONNECTION_CHECK_INTERVAL_S (2 * 60) /**< Link check interval in Idle. */
#define COMMUNICATION_EVENT_CHECK_INTERVAL_MS     (200)    /**< Wait interval; longest delay to see a Start. */

#define COMMUNICATION_NETWORK_RECORD "wifi/network" /**< Storage name of the joined network. */

#define COMMUNICATION_WORK_SCAN                 BIT(0) /**< Scan started. */
#define COMMUNICATION_WORK_CONNECTION           BIT(1) /**< Connect request pending. */
#define COMMUNICATION_WORK_PORTAL               BIT(2) /**< Setup page served. */
#define COMMUNICATION_WORK_DHCP                 BIT(3) /**< DHCP server running. */
#define COMMUNICATION_WORK_HOTSPOT              BIT(4) /**< Hotspot open. */
#define COMMUNICATION_WORK_TIME_SYNCHRONIZATION BIT(5) /**< Time synchronization accepted and not yet released. */
#define COMMUNICATION_WORK_SECURE_CONNECTION    BIT(6) /**< Secure connection accepted and not yet released; a retained connection is not work. */

#define COMMUNICATION_PUBLIC_NTP_SERVER                    "pool.ntp.org"   /**< Public NTP server for time synchronization. */
#define COMMUNICATION_TIME_UNCERTAINTY_BUDGET_MICROSECONDS (100000)         /**< P25-UNCERTAINTY-BUDGET: largest accepted SNTP uncertainty. */
#define COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS      (45000000000ULL) /**< P25-MAPPING: 12.5 h = (1 s - 100 ms) / 20 ppm between anchor and measurement end. */
#define COMMUNICATION_SECURE_PREPARATION_TIMEOUT_S         (10)             /**< P26-ATTEMPT: SNTP, DNS, TCP, TLS and verification during Idle preparation. */
#define COMMUNICATION_SECURE_RETRY_DELAY_S                 (60)             /**< P26-RETRY: gap after a failed or interrupted issued preparation. */

#define COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S (5) /**< P26-KEEPALIVE: the device closes an idle connection this long before the server. */

#define COMMUNICATION_REGISTRATION_TIMEOUT_S     (10) /**< P27-REGISTRATION: one attempt including transport recovery, POST, parsing and flash save. */
#define COMMUNICATION_REGISTRATION_RETRY_DELAY_S (60) /**< P27-REGISTRATION: gap after the first failed or an interrupted issued attempt; doubles with every further failure. */
#define COMMUNICATION_REGISTRATION_ATTEMPTS      (4)  /**< P27-REGISTRATION: failed attempts until registration is unavailable until restart. */

#define COMMUNICATION_DELIVERY_ATTEMPTS           (4)    /**< P13: attempts at most, within the global deadline. */
#define COMMUNICATION_DELIVERY_SETUP_TIMEOUT_MS   (3000) /**< P13: connection setup (SNTP, DNS, TCP, TLS) of an attempt without a reusable connection. */
#define COMMUNICATION_DELIVERY_RECEIPT_TIMEOUT_MS (1000) /**< P13: write and receipt of an attempt. */
#define COMMUNICATION_DELIVERY_RETRY_GAP_MS       (2000) /**< P13: gap after a failed attempt. */
#define COMMUNICATION_DELIVERY_CLEANUP_RESERVE_MS (1000) /**< P13: one P23 stop bound kept before the global deadline for cancellation and release. */

#define COMMUNICATION_SECONDS_PER_DAY        (86400U)  /**< Seconds of one UTC day. */
#define COMMUNICATION_DAYS_BEFORE_UNIX_EPOCH (719468U) /**< Days from 0000-03-01 to 1970-01-01 in the Gregorian calendar. */
#define COMMUNICATION_DAYS_PER_ERA           (146097U) /**< Days of one 400-year Gregorian cycle. */
#define COMMUNICATION_DAYS_PER_CENTURY       (36524U)  /**< Days of a century with 24 leap days. */
#define COMMUNICATION_DAYS_PER_FIVE_MONTHS   (153U)    /**< Days of five consecutive months beginning with March. */

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** State of the communication thread, as seen by L2_CONTROL. */
enum communication_state
{
    COMMUNICATION_STATE_RUNNING, /**< Boot, Idle or recovery. */
    COMMUNICATION_STATE_SETUP,   /**< Setup runs; a 2 s hold is ignored. */
    COMMUNICATION_STATE_STOPPED, /**< Wi-Fi work stopped for listening. */
    COMMUNICATION_STATE_OFFLINE, /**< Wi-Fi init failed; the thread has ended. */
};

/** Condition observed by the shared bounded wait. */
enum communication_wait_target
{
    COMMUNICATION_WAIT_CONTROL_EVENT, /**< Wait for a control event or the supplied timeout, then refresh the listening request. */
    COMMUNICATION_WAIT_DELAY,         /**< Wait for the full delay; Start ends it immediately when observed. */
    COMMUNICATION_WAIT_CONNECTION,    /**< Wait for a join result; completion, failure, deadline or Start ends it. */
    COMMUNICATION_WAIT_SCAN_LIST,     /**< Wait for the complete scan list; completion, failure, deadline or Start ends it. */
    COMMUNICATION_WAIT_WIFI_STOP,     /**< Wait for a stopped/offline acknowledgement of Start, or return pending at the deadline. */
};

/** Configuration cause from the boot read of the server profile image. */
enum communication_server_profile_state
{
    COMMUNICATION_SERVER_PROFILE_MISSING,               /**< Erased partition; no secure connection is attempted. */
    COMMUNICATION_SERVER_PROFILE_INVALID_IMAGE,         /**< Unreadable image, or bad magic, version, length or CRC-32. */
    COMMUNICATION_SERVER_PROFILE_INVALID_CONFIGURATION, /**< Valid image whose contents cannot be used. */
    COMMUNICATION_SERVER_PROFILE_CONFIGURED,            /**< Server configured; secure transport can become available. */
};

/** How setup ended. */
enum communication_setup_result
{
    COMMUNICATION_SETUP_RUNNING,     /**< Setup still serves the page. */
    COMMUNICATION_SETUP_CONNECTED,   /**< Joined a network; the page showed the result. */
    COMMUNICATION_SETUP_CANCELLED,   /**< Cancel on the page or 5 min without activity. */
    COMMUNICATION_SETUP_FAILED,      /**< A scan failed; setup cannot continue. */
    COMMUNICATION_SETUP_INTERRUPTED, /**< Listening started. */
};

/** Wi-Fi work that must be stopped before listening. */
struct communication_work
{
    uint32_t bit;      /**< COMMUNICATION_WORK_* bit. */
    int (*stop)(void); /**< Stops the work; 0 on success. */
    const char *name;  /**< Name for the log. */
};

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

/** Work in the order it is stopped: network work first, then the setup services. */
static const struct communication_work communication_WorkList[] = {
    {COMMUNICATION_WORK_TIME_SYNCHRONIZATION, wifi_cancelTimeSynchronization, "Time synchronization"},
    {COMMUNICATION_WORK_SECURE_CONNECTION, wifi_cancelSecureConnection, "Secure connection"},
    {COMMUNICATION_WORK_SCAN, wifi_cancelScan, "Scan"},
    {COMMUNICATION_WORK_CONNECTION, wifi_disconnect, "Connect request"},
    {COMMUNICATION_WORK_PORTAL, portal_stop, "Setup page"},
    {COMMUNICATION_WORK_DHCP, wifi_stopDHCPServer, "DHCP server"},
    {COMMUNICATION_WORK_HOTSPOT, wifi_stopHotspot, "Hotspot"},
};

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL VARIABLES                                                     */
/***********************************************************************/

static communication_feedback_handler communication_FeedbackHandler; /**< Set before the thread starts; only read afterwards. */

K_THREAD_STACK_DEFINE(communication_Stack, COMMUNICATION_THREAD_STACK_SIZE); /**< Communication stack. */
K_SEM_DEFINE(communication_ControlChanged, 0, 1);                            /**< Wakes the thread after an event. */

static struct k_thread communication_ThreadData; /**< Communication thread. */

/* Shared with L2_CONTROL; protected by communication_ControlLock. */
static struct k_spinlock communication_ControlLock;                            /**< Protects the variables below. */
static bool communication_ListeningIsRequested;                                /**< L2_CONTROL listens or is about to. */
static bool communication_SetupIsRequested;                                    /**< 2 s hold not yet handled. */
static enum communication_state communication_State;                           /**< State of the thread. */
static bool communication_WiFiIsConfigured;                                    /**< A stored network exists; published by the thread. */
static bool communication_DeliveryIsPossible;                                  /**< Saved Device registration and configured server; published by the thread. */
static bool communication_DeliveryIsPending;                                   /**< An admitted job waits for or runs in the thread. */
static struct communication_delivery communication_Delivery;                   /**< Frozen copy of the admitted result. */
static char communication_DeliveryServerDeviceId[FHIR_SERVER_DEVICE_ID_SIZE];  /**< Server Device id published at admission; never copied again. */
static struct timespec communication_DeliveryUtcEnd;                           /**< UTC measurement end once frozen; the thread may freeze it while the job is pending. */
static bool communication_DeliveryUtcEndIsFrozen;                              /**< DeliveryUtcEnd is frozen, at admission or by the thread's first qualifying mapping. */
static k_timepoint_t communication_DeliveryDeadline;                           /**< P13 global deadline of the admitted job. */
static enum communication_delivery_outcome communication_DeliveryOutcome;      /**< Outcome of the latest job. */
static char communication_PublishedServerDeviceId[FHIR_SERVER_DEVICE_ID_SIZE]; /**< Copy of ServerDeviceId for admission; valid while DeliveryIsPossible. */

/* Written only by the communication thread, under communication_ControlLock; the thread reads them without it. */
static struct applied_time_anchor communication_AppliedTimeAnchor; /**< Anchor from the last successful Apply. */
static bool communication_AppliedTimeAnchorIsValid;                /**< AppliedTimeAnchor holds an applied anchor. */

/* Used by the communication thread only. */
static bool communication_ListeningIsActive;            /**< Copy of ListeningIsRequested from the last event check. */
static uint32_t communication_PendingWork;              /**< COMMUNICATION_WORK_* bits not yet stopped. */
static struct wifi_network communication_StoredNetwork; /**< Network for boot and recovery. */
static bool communication_StoredNetworkIsValid;         /**< StoredNetwork holds a network. */
static bool communication_CleanupFaultIsLatched;
static bool communication_BootJoinIsPending;
static int communication_BootAttemptsUsed;
static bool communication_RecoveryIsAllowed;                               /**< A connection was up and no recovery has failed since. */
static struct portal_request communication_PageRequest;                    /**< Last page request, with password. */
static struct wifi_scan_entry communication_ScanList[WIFI_SCAN_LIST_SIZE]; /**< Networks for the page. */
static size_t communication_ScanCount;                                     /**< Valid entries in ScanList. */

static struct storage_server_profile communication_ServerProfile EXT_RAM_BSS_ATTR; /**< Boot copy of the server profile image, in PSRAM. */
static enum communication_server_profile_state communication_ServerProfileState;   /**< Boot result; secure transport requires CONFIGURED. */
static struct wifi_secure_server communication_SecureServer;                       /**< Validity of the server profile's certificate, from L1_WIFI at boot. */
static bool communication_TransportIsVerified;                                     /**< The last handshake verified the server with the clock of its own setup. */
static bool communication_SecureConnectionIsRetained;                              /**< A verified connection stays open for reuse. */
static k_timepoint_t communication_SecureConnectionIdleDeadline;                   /**< The retained connection is closed at this time. */
static uint64_t communication_SecureConnectionAnchorLimitMicroseconds;             /**< P25-MAPPING: monotonic time until which the clock anchor of the handshake qualifies for a delivery. */
static k_timepoint_t communication_NextPreparationTime;                            /**< No Idle preparation before this time after a failed or interrupted attempt. */
static bool communication_ServerConnectionFailureIsLatched;                        /**< SERVER_CONNECTION_FAILURE was logged and reported in the current unavailable episode; once per episode. */

/* Device registration (design/COMMUNICATION/server-communication.md); used by the communication thread only. */
static char communication_PhysicalIdentifier[WIFI_DEVICE_IDENTIFIER_SIZE];      /**< Factory identity; "" when it could not be read. */
static bool communication_RegistrationIsAvailable;                              /**< Identity and record backend usable; false keeps registration off until restart. */
static bool communication_RegistrationIsReady;                                  /**< A saved record binds ServerDeviceId to this server and device. */
static bool communication_RegistrationIsUnsaved;                                /**< ServerDeviceId came from the server but its record save failed. */
static char communication_ServerDeviceId[FHIR_SERVER_DEVICE_ID_SIZE];           /**< Validated id; meaningful when ready or unsaved. */
static k_timepoint_t communication_NextRegistrationTime;                        /**< No registration attempt before this time after a failed or interrupted one. */
static bool communication_RegistrationFailureIsLatched;                         /**< DEVICE_REGISTRATION_FAILURE was logged and reported in the current episode; once per episode. */
static int communication_RegistrationFailedAttempts;                            /**< Failed issued attempts since boot; interrupted ones are not counted. */
static char communication_RequestBody[FHIR_OUTGOING_BODY_CAPACITY];             /**< Frozen body of the current request. */
static char communication_RequestCondition[FHIR_OBSERVATION_CONDITION_SIZE];    /**< If-None-Exist value; sized for the longer Observation condition. */
static struct wifi_http_response communication_Response EXT_RAM_BSS_ATTR;       /**< Response of the current exchange, in PSRAM. */
static uint8_t communication_RegistrationRecord[FHIR_REGISTRATION_RECORD_SIZE]; /**< Stored record, read at boot and encoded for each save. */
static bool communication_ObservationIsFrozen;                                  /**< RequestBody and RequestCondition hold the current job's Observation. */
static size_t communication_RequestBodyLength;                                  /**< Bytes of the frozen Observation body. */

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

/**
 * @brief Thread for handling communication tasks.
 *
 * @param[in] arg1 Unused parameter.
 * @param[in] arg2 Unused parameter.
 * @param[in] arg3 Unused parameter.
 */
static void communication_thread(void *arg1, void *arg2, void *arg3);

/**
 * @brief Read the server profile image once and record whether secure transport can be available.
 *
 * A missing or invalid image is logged with its configuration cause and
 * never blocks Wi-Fi setup or offline listening.
 */
static void communication_loadServerProfile(void);

/**
 * @brief Load the stored network and connect, or run setup if none is stored.
 */
static void communication_connectAtBoot(void);

/**
 * @brief Run one Idle pass: setup on a 2 s hold, otherwise wait and check the link.
 */
static void communication_runIdleCycle(void);

/**
 * @brief Reconnect if the link was lost in Idle; run setup if all attempts fail.
 */
static void communication_recoverConnection(void);

/**
 * @brief Run one time-synchronization attempt under L2_CONTROL's network lease.
 *
 * @param[in] deadline The time by which the attempt must complete.
 *
 * @return 0 with a published time anchor; -ETIMEDOUT if the deadline has passed before
 *         the attempt or no sample is applied within it; -ENETDOWN while network work
 *         is disabled until restart; -ECANCELED if listening holds the lease or starts
 *         during the attempt; -ENOTCONN without a station IPv4 address; -ERANGE if the
 *         sample's uncertainty exceeds the mapping budget; or the negative error of L1_WIFI.
 *         -ETIMEDOUT before the attempt, -ENETDOWN, -ENOTCONN and -ECANCELED for a held
 *         lease mean that no attempt was issued.
 */
static int communication_synchronizeTime(k_timepoint_t deadline);

/**
 * @brief Prepare a verified secure connection under L2_CONTROL's network lease.
 * @param[in] deadline Enclosing Idle or delivery setup deadline, shared with SNTP.
 * @return 0 only with a verified connection. Without an issued attempt: -ENETDOWN while
 *         network work is disabled until restart, -ECANCELED while listening holds the
 *         lease, -ENOTCONN without a station IPv4 address, -ENOENT without a valid server
 *         profile image, -ETIMEDOUT if the deadline has passed. -EACCES if the certificate
 *         is not valid at the synchronized UTC time; no ClientHello is sent. Otherwise the
 *         error of a failed close of the retained connection, or the result of
 *         communication_synchronizeTime() or communication_connectSecurely().
 *         communication_attemptDelivery() ends the job on -EACCES, -ENOENT and -ECANCELED.
 */
static int communication_prepareSecureConnection(k_timepoint_t deadline);

/**
 * @brief Run one secure connection inside the enclosing setup and wait for it.
 * @param[in]  deadline Enclosing setup deadline.
 * @param[out] cause    Failure cause from L1_WIFI.
 * @return 0 with a verified connection, -ECANCELED if listening started, or a negative error code.
 */
static int communication_connectSecurely(k_timepoint_t deadline, enum wifi_secure_connection_cause *cause);

/** @brief Prepare the secure connection in Idle when due: one ten-second setup, then readiness or the retry gap. */
static void communication_prepareTransportInIdle(void);

/** @brief Close the retained connection once its idle time reaches the device keep-alive timeout. */
static void communication_closeIdleSecureConnection(void);

/** @brief Whether a request may use the retained connection instead of a new setup with its own SNTP exchange. */
static bool communication_isRetainedConnectionReusable(void);

/**
 * @brief Time until the next Idle transport duty.
 * @param[in] limit Longest wait the caller allows.
 * @return The shorter of @p limit and the time to the next preparation or keep-alive close.
 */
static k_timeout_t communication_timeUntilTransportDuty(k_timeout_t limit);

/** @brief Latch WIFI_CLEANUP_FAILURE and report it to L2_CONTROL once: network work stays disabled until restart; audio may still start. */
static void communication_latchCleanupFault(void);

/** @brief Monotonic time since the retained clock anchor was applied, in microseconds. */
static uint64_t communication_getAnchorAgeMicroseconds(void);

/**
 * @brief Start the idle time of the retained connection anew.
 *
 * The connection is closed after the device keep-alive timeout.
 */
static void communication_restartSecureConnectionIdleDeadline(void);

/**
 * @brief Get the time for which the retained connection may still be kept.
 *
 * @return Time until the earlier of the idle deadline and the clock anchor limit of the handshake;
 *         K_NO_WAIT once either has passed.
 */
static k_timeout_t communication_getSecureConnectionRetainTimeout(void);

/**
 * @brief Map a measurement-end monotonic timestamp using the retained time anchor.
 *
 * The thread calls this freely; any other context must hold communication_ControlLock.
 *
 * @param[in] measurementEndMonotonicMicroseconds Measurement-end kernel timestamp.
 * @param[out] utcEnd UTC measurement end; unchanged on failure.
 * @return 0 for an eligible mapping, or a negative error code.
 */
static int communication_mapMeasurementEndTime(uint64_t measurementEndMonotonicMicroseconds, struct timespec *utcEnd);

/**
 * @brief Wait until the selected condition is met, Start interrupts it or the time is over.
 *
 * @param[in] target  Condition to wait for.
 * @param[in] timeout Longest wait.
 *
 * @return 0 when the condition is met, -ECANCELED if listening started,
 *         -ETIMEDOUT if a join or scan gave no result in time,
 *         -EAGAIN if Wi-Fi has not stopped in time, or a Wi-Fi error code.
 */
static int communication_waitForCondition(enum communication_wait_target target, k_timeout_t timeout);

/**
 * @brief Check the selected condition once.
 *
 * Join and scan checks wait up to one event check interval for the radio.
 *
 * @param[in] target   Condition to check.
 * @param[in] deadline End of the whole wait.
 *
 * @return 0 when the condition is met, -EAGAIN while it is pending, or the error that ended it.
 */
static int communication_checkWaitTarget(enum communication_wait_target target, k_timepoint_t deadline);

/**
 * @brief Pause before the next check of the selected condition.
 *
 * @param[in] target   Condition that is waited for.
 * @param[in] deadline End of the whole wait.
 */
static void communication_pauseBeforeNextCheck(enum communication_wait_target target, k_timepoint_t deadline);

/** @brief Take over the listening request that L2_CONTROL posted last. */
static void communication_updateListeningState(void);

/**
 * @brief Tell whether a 2 s hold waits for setup.
 *
 * @return True if setup is requested.
 */
static bool communication_isSetupRequested(void);

/**
 * @brief Pass Wi-Fi workflow feedback to the registered handler.
 *
 * @param[in] code Catalogue code to report.
 */
static void communication_reportFeedback(enum feedback_code code);

/**
 * @brief Set the state of the thread.
 *
 * @param[in] state New state.
 */
static void communication_setState(enum communication_state state);

/**
 * @brief Stop all pending Wi-Fi work; a connected station stays connected.
 *
 * Each pending stop is tried once; a failed stop latches a restart-required fault.
 * Audio may start afterwards, including after a latched cleanup fault (REQ-13);
 * further Wi-Fi work stays disabled until restart even if services remain pending.
 */
static void communication_stopWiFiWork(void);

/**
 * @brief Run an attempt function up to @p attempts times, COMMUNICATION_RETRY_DELAY_S apart.
 *
 * @param[in] tryOnce  One attempt; returns 0 on success.
 * @param[in] network  Argument for @p tryOnce.
 * @param[in] attempts Number of attempts in total.
 * @param[in] workBit  Work of the attempt; no retry while it is still pending.
 * @param[in] name     Name for the log.
 *
 * @return 0 on success, -ECANCELED if listening started, or the last error code.
 */
static int communication_retry(int (*tryOnce)(const struct wifi_network *network), const struct wifi_network *network, int attempts, uint32_t workBit, const char *name);

/**
 * @brief Send one connect request and wait until online.
 *
 * @param[in] network Network to join.
 *
 * @return 0 when online, -ECANCELED if listening started, or an error code.
 */
static int communication_tryConnect(const struct wifi_network *network);

/**
 * @brief Run one scan and wait for its list.
 *
 * @param[in] network Unused; the signature matches communication_retry().
 *
 * @return 0 on success, -ECANCELED if listening started, or an error code.
 */
static int communication_tryScan(const struct wifi_network *network);

/**
 * @brief Connect to a network, with COMMUNICATION_RETRY_DELAY_S between failed attempts.
 *
 * @param[in] network  Network to join.
 * @param[in] attempts Number of attempts in total.
 *
 * @return 0 when online, -ECANCELED if listening started, or the last error code.
 */
static int communication_connectToNetwork(const struct wifi_network *network, int attempts);

/**
 * @brief Scan into communication_ScanList and publish the list for the page.
 *
 * If all attempts fail, the previous list stays.
 *
 * @return 0 on success, -ECANCELED if listening started, or the last error code.
 */
static int communication_scanNetworks(void);

/**
 * @brief Run the whole setup: scan, open the page, serve it, close it.
 */
static void communication_runSetup(void);

/**
 * @brief Start one setup service, unless listening has started.
 *
 * @param[in] workBit Work bit of the service.
 * @param[in] start   Starts the service; 0 on success.
 *
 * @return 0 on success, -ECANCELED if listening started, or the error code of @p start.
 */
static int communication_startService(uint32_t workBit, int (*start)(void));

/**
 * @brief Start the hotspot, the DHCP server and the page.
 *
 * @return 0 on success, or the error code of the step that failed.
 */
static int communication_openSetup(void);

/**
 * @brief Serve requests from the page until setup ends.
 *
 * @param[out] error Cause when setup failed, otherwise 0.
 *
 * @return How setup ended.
 */
static enum communication_setup_result communication_servePage(int *error);

/**
 * @brief Handle the request in communication_PageRequest.
 *
 * @param[out] error Cause when setup failed, otherwise unchanged.
 *
 * @return COMMUNICATION_SETUP_RUNNING to keep serving, otherwise how setup ended.
 */
static enum communication_setup_result communication_handlePageRequest(int *error);

/**
 * @brief Connect to the network from the page request, then save it or show the cause.
 *
 * @return 0 if connected, -ECANCELED if listening started, or the error the page shows.
 */
static int communication_handleConnectRequest(void);

/**
 * @brief Save the joined network, COMMUNICATION_SAVE_ATTEMPTS in total, and keep it for reconnects.
 *
 * @param[in] network Joined network.
 */
static void communication_saveNetwork(const struct wifi_network *network);

/**
 * @brief Drop page requests sent while a join ran.
 */
static void communication_discardPageRequests(void);

/**
 * @brief Close the page, the DHCP server and the hotspot.
 *
 * @param[in] outcome How setup ended; Cancel, timeout and failure show a notice first.
 * @param[in] error   Cause shown with the notice, or 0.
 */
static void communication_closeSetup(enum communication_setup_result outcome, int error);

/**
 * @brief Read this device's identity and the stored registration record once at boot.
 *
 * Requires communication_loadServerProfile() first. A matching record makes the
 * registration ready without a request. A missing, malformed or mismatched record
 * leaves it to conditional registration in Idle. A failed identity or record read
 * makes registration unavailable until restart and latches DEVICE_REGISTRATION_FAILURE.
 */
static void communication_loadRegistration(void);

/**
 * @brief Register the Device in Idle when due: one ten-second attempt, then readiness or the retry gap.
 *
 * Missing prerequisites defer the attempt without consuming it: no configured server,
 * no station address, no verified transport (communication_TransportIsVerified),
 * listening, a latched cleanup fault, registration unavailable or already ready,
 * or a retry gap that has not ended.
 */
static void communication_registerInIdle(void);

/**
 * @brief One registration attempt: transport, conditional POST /Device, validated id, saved record.
 *
 * @param[in] deadline End of the attempt; transport recovery, request, parsing and save share it.
 *
 * @return 0 when the record is saved and readiness published, -ECANCELED if listening
 *         started, or the negative cause of the failed step.
 */
static int communication_registerDevice(k_timepoint_t deadline);

/**
 * @brief Get a validated server Device id: transport, conditional POST /Device, parsed response.
 *
 * A stale retained connection is rebuilt once inside the attempt.
 *
 * @param[in] deadline End of the attempt.
 *
 * @return 0 with communication_ServerDeviceId set, -EBADMSG for a response without a usable id,
 *         -ECANCELED if listening started, or the negative cause of the failed step.
 */
static int communication_postDeviceRegistration(k_timepoint_t deadline);

/**
 * @brief Save the registration record of communication_ServerDeviceId for this server and device.
 *
 * On failure the id is kept as unsaved, so the next attempt only repeats the save.
 *
 * @return 0 when the record is saved, or a negative error code.
 */
static int communication_saveRegistration(void);

/**
 * @brief Send one request over the retained verified connection and wait for its response.
 *
 * Fills communication_Response. Afterwards communication_SecureConnectionIsRetained
 * reflects whether L1_WIFI kept the connection.
 *
 * @param[in] request  Request; borrowed until this call returns.
 * @param[in] deadline End of write and receipt.
 *
 * @return 0 with a complete response of any status, -ECANCELED if listening started,
 *         -ETIMEDOUT at the deadline, -ENOTCONN for a stale connection, or another L1_WIFI result.
 */
static int communication_exchange(const struct wifi_http_request *request, k_timepoint_t deadline);

/**
 * @brief Publish to L2_CONTROL whether Wi-Fi is configured and delivery prerequisites hold.
 *
 * Call after every change of communication_StoredNetworkIsValid or communication_RegistrationIsReady.
 */
static void communication_publishDeliveryPrerequisites(void);

/**
 * @brief Run the admitted job under P13 and publish its outcome.
 *
 * At most COMMUNICATION_DELIVERY_ATTEMPTS attempts, a gap of COMMUNICATION_DELIVERY_RETRY_GAP_MS
 * after each failed one, all within the global deadline less the cleanup reserve.
 */
static void communication_runDelivery(void);

/**
 * @brief One delivery attempt: connection setup when none is retained, frozen request, receipt.
 *
 * @param[in] deadline Global deadline less the cleanup reserve.
 *
 * @return 0 for a 201 or 200 receipt; -EAGAIN for a retryable failure; -ENOTCONN for a stale
 *         retained connection found before any receipt (replaced without consuming the attempt);
 *         -ENODATA while no qualifying clock anchor maps the measurement end; -EPERM for a
 *         terminal outcome.
 */
static int communication_attemptDelivery(k_timepoint_t deadline);

/**
 * @brief Freeze the Observation body and conditional-create identity once per job.
 *
 * Serializes only the job's frozen inputs: the result, the Device id from admission and the
 * UTC end. An end not frozen at admission is frozen here from the first qualifying anchor.
 *
 * @return 0 when frozen, -ENODATA while no qualifying anchor maps the measurement end, or
 *         the L1_FHIR error.
 */
static int communication_freezeObservation(void);

/**
 * @brief The earlier of a deadline and now plus a limit.
 *
 * @param[in] deadline Enclosing deadline.
 * @param[in] limit    Longest budget of the step.
 *
 * @return The deadline of the step.
 */
static k_timepoint_t communication_limitDeadline(k_timepoint_t deadline, k_timeout_t limit);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

LOG_MODULE_REGISTER(communication, LOG_LEVEL_INF);

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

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

    /* A new Start or Stop needs a new confirmation from the thread. */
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
    return communication_waitForCondition(COMMUNICATION_WAIT_WIFI_STOP, timeout);
}

int communication_submitDelivery(const struct communication_delivery *delivery, k_timepoint_t deadline)
{
    int result = 0;

    bool isDeliveryInvalid = true;

    if(delivery != NULL)
    {
        const bool isKindUnknown = ((delivery->kind != COMMUNICATION_DELIVERY_HEART_RATE) && (delivery->kind != COMMUNICATION_DELIVERY_POOR_SIGNAL));
        /* A heart rate needs a value above 0 that L1_FHIR can write with its declared precision. */
        const bool isHeartRateInvalid = ((delivery->kind == COMMUNICATION_DELIVERY_HEART_RATE) && ((delivery->heartRateScaled == 0U) || (delivery->heartRateDecimalPlaces > FHIR_HEART_RATE_DECIMAL_PLACES_MAX)));

        isDeliveryInvalid = (isKindUnknown || isHeartRateInvalid);
    }

    if(isDeliveryInvalid)
    {
        result = -EINVAL;
    }
    else
    {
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
            /* A qualifying anchor freezes the end now; otherwise the thread freezes it once from a later setup's anchor. */
            communication_DeliveryUtcEndIsFrozen = (communication_mapMeasurementEndTime(delivery->measurementEndMonotonicMicroseconds, &communication_DeliveryUtcEnd) == 0);
            communication_DeliveryDeadline = deadline;
            communication_DeliveryIsPending = true;
            communication_DeliveryOutcome = COMMUNICATION_DELIVERY_PENDING;

            /* The job takes the lease from listening in the same step, so the thread never wakes into Idle work without it. */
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
        else
        {
            /* Busy and offline need no log here. */
        }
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

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static void communication_thread(void *arg1, void *arg2, void *arg3)
{
    ARG_UNUSED(arg1);
    ARG_UNUSED(arg2);
    ARG_UNUSED(arg3);

    /* On failure the stored network cannot be read either, so setup opens. */
    (void)storage_init();

    int result = wifi_init();

    if(result != 0)
    {
        /* Audio works without Wi-Fi, so L2_CONTROL must not wait for this thread. */
        LOG_ERR("Wi-Fi init failed (%d); device stays offline", result);
        communication_setState(COMMUNICATION_STATE_OFFLINE);
    }
    else
    {
        communication_loadServerProfile();
        communication_loadRegistration();
        communication_connectAtBoot();

        for(;;)
        {
            communication_runIdleCycle();
        }
    }
}

static void communication_loadServerProfile(void)
{
    const int result = storage_readServerProfile(&communication_ServerProfile);
    const uint32_t keepAliveMarginSeconds = (uint32_t)COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S;

    if(result == -ENOENT)
    {
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_MISSING;
        LOG_WRN("Secure transport unavailable: no server profile image");
    }
    else if(result != 0)
    {
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_INVALID_IMAGE;
        LOG_ERR("Secure transport unavailable: invalid server profile image (%d)", result);
    }
    else if(communication_ServerProfile.serverKeepAliveSeconds <= keepAliveMarginSeconds)
    {
        /* The device keep-alive is the server value minus the margin, so it must stay positive. */
        communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_INVALID_CONFIGURATION;
        LOG_ERR("Secure transport unavailable: invalid configuration, server keep-alive %u s must exceed %d s",
                communication_ServerProfile.serverKeepAliveSeconds,
                COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S);
    }
    else
    {
        /* storage_server_profile counts no NUL; mbedTLS needs it counted to parse PEM. */
        const int configurationResult = wifi_configureSecureServer(communication_ServerProfile.baseUrl,
                                                                   communication_ServerProfile.certificate,
                                                                   communication_ServerProfile.certificateLength + 1U,
                                                                   &communication_SecureServer);
        if(configurationResult != 0)
        {
            /* No fallback endpoint or certificate: secure transport stays unavailable; offline listening works. */
            communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_INVALID_CONFIGURATION;
            LOG_ERR("Secure transport unavailable: invalid configuration, endpoint or certificate rejected (%d)", configurationResult);
        }
        else
        {
            communication_ServerProfileState = COMMUNICATION_SERVER_PROFILE_CONFIGURED;
            LOG_INF("Server %s configured", communication_ServerProfile.baseUrl);
        }
    }
}

static void communication_connectAtBoot(void)
{
    int result = storage_read(COMMUNICATION_NETWORK_RECORD, &communication_StoredNetwork, sizeof(communication_StoredNetwork));
    bool isReadNetworkValid = false;

    if(result == 0)
    {
        isReadNetworkValid = wifi_isValidNetwork(&communication_StoredNetwork);
    }

    if((result == 0) && !isReadNetworkValid)
    {
        /* A damaged record must not reach the connect request. */
        (void)memset(&communication_StoredNetwork, 0, sizeof(communication_StoredNetwork));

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
    }
    else
    {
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
}

static void communication_runIdleCycle(void)
{
    (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT, K_NO_WAIT);

    communication_stopWiFiWork();

    /* An admitted job has the lease before any other work; during listening, Start has cancelled it and it ends before the release is confirmed. */
    communication_runDelivery();

    bool isSetupRequested = false;

    if(!communication_ListeningIsActive && !communication_CleanupFaultIsLatched)
    {
        isSetupRequested = communication_isSetupRequested();
    }

    if(communication_ListeningIsActive)
    {
        k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);

        if(communication_ListeningIsRequested)
        {
            communication_State = COMMUNICATION_STATE_STOPPED;
        }
        else
        {
            communication_State = COMMUNICATION_STATE_RUNNING;
        }

        k_spin_unlock(&communication_ControlLock, key);

        (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT, K_FOREVER);

        if(!communication_ListeningIsActive)
        {
            /* Back in Idle: the finalized job runs before a recovery that listening interrupted. */
            communication_runDelivery();
            communication_recoverConnection();
        }
    }
    else if(communication_CleanupFaultIsLatched)
    {
        (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT, K_FOREVER);

        /* A job submitted after the fault still needs its terminal outcome. */
        communication_runDelivery();
    }
    else if(isSetupRequested)
    {
        communication_runSetup();
    }
    else if(communication_BootJoinIsPending)
    {
        communication_recoverConnection();
    }
    else
    {
        (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT,
                                             communication_timeUntilTransportDuty(K_SECONDS(COMMUNICATION_CONNECTION_CHECK_INTERVAL_S)));

        if(!communication_ListeningIsActive)
        {
            communication_runDelivery();
            communication_recoverConnection();
            communication_closeIdleSecureConnection();
            communication_prepareTransportInIdle();
            communication_registerInIdle();
        }
    }
}

static void communication_recoverConnection(void)
{
    if(communication_CleanupFaultIsLatched)
    {
        return;
    }

    bool isSetupRequested = false;

    if(communication_BootJoinIsPending && !communication_ListeningIsActive)
    {
        isSetupRequested = communication_isSetupRequested();
    }

    /* Resume interrupted boot attempts only while Idle and without a setup request. */
    if(communication_BootJoinIsPending && !communication_ListeningIsActive && !isSetupRequested)
    {
        (void)communication_waitForCondition(COMMUNICATION_WAIT_DELAY, K_SECONDS(COMMUNICATION_RETRY_DELAY_S));
        int remainingAttempts = COMMUNICATION_STORED_CONNECT_ATTEMPTS - communication_BootAttemptsUsed;
        int result;
        if(communication_ListeningIsActive)
        {
            result = -ECANCELED;
        }
        else
        {
            result = communication_connectToNetwork(&communication_StoredNetwork, remainingAttempts);
        }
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

    const bool isSetupStillRequested = communication_isSetupRequested();
    bool isConnected = false;

    if(!isSetupStillRequested && communication_RecoveryIsAllowed && communication_StoredNetworkIsValid)
    {
        isConnected = wifi_isConnected();
    }

    /* Reconnect only an eligible stored station whose link has been lost. */
    if(!isSetupStillRequested && communication_RecoveryIsAllowed && communication_StoredNetworkIsValid && !isConnected)
    {
        LOG_WRN("Wi-Fi link lost; reconnecting");
        communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);

        int result = communication_connectToNetwork(&communication_StoredNetwork, COMMUNICATION_STORED_CONNECT_ATTEMPTS);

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
        else
        {
            /* Listening started; RecoveryIsAllowed stays set, so Idle tries again. */
        }
    }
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

    const bool isConnected = wifi_isConnected();

    if(!isConnected)
    {
        return -ENOTCONN;
    }
    if(communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED)
    {
        return -ENOENT;
    }

    const bool isDeadlineExpired = sys_timepoint_expired(deadline);

    if(isDeadlineExpired)
    {
        return -ETIMEDOUT;
    }

    /* A new setup must verify the server again before any request. */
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

    /* The clock comes from this setup's own exchange, never from an older anchor. */
    int result = communication_synchronizeTime(deadline);
    if(result != 0)
    {
        if(result != -ECANCELED)
        {
            LOG_WRN("Server connection: time synchronization failed (%d)", result);
        }
        return result;
    }
    /* Convert days since 1970-01-01 to a Gregorian calendar date with integer arithmetic, without a C library time function. */
    const uint64_t secondsOfDay = communication_AppliedTimeAnchor.utc_seconds % COMMUNICATION_SECONDS_PER_DAY;
    const uint64_t shiftedDays = (communication_AppliedTimeAnchor.utc_seconds / COMMUNICATION_SECONDS_PER_DAY) + COMMUNICATION_DAYS_BEFORE_UNIX_EPOCH;
    const uint64_t era = shiftedDays / COMMUNICATION_DAYS_PER_ERA;
    const uint64_t dayOfEra = shiftedDays - (era * COMMUNICATION_DAYS_PER_ERA);
    const uint64_t yearOfEra = (dayOfEra - (dayOfEra / 1460U) + (dayOfEra / COMMUNICATION_DAYS_PER_CENTURY) - (dayOfEra / 146096U)) / 365U;
    const uint64_t dayOfYear = dayOfEra - ((365U * yearOfEra) + (yearOfEra / 4U) - (yearOfEra / 100U));
    const uint64_t monthIndex = ((5U * dayOfYear) + 2U) / COMMUNICATION_DAYS_PER_FIVE_MONTHS;
    const unsigned int day = (unsigned int)(dayOfYear - (((COMMUNICATION_DAYS_PER_FIVE_MONTHS * monthIndex) + 2U) / 5U) + 1U);
    const unsigned int month = (unsigned int)((monthIndex < 10U) ? (monthIndex + 3U) : (monthIndex - 9U));
    const unsigned int year = (unsigned int)((yearOfEra + (era * 400U)) + ((month <= 2U) ? 1U : 0U));

    LOG_DBG("Time synchronized: %04u-%02u-%02u %02u:%02u:%02u.%03u UTC, uncertainty %u us",
            year,
            month,
            day,
            (unsigned int)(secondsOfDay / 3600U),
            (unsigned int)((secondsOfDay % 3600U) / 60U),
            (unsigned int)(secondsOfDay % 60U),
            (unsigned int)(communication_AppliedTimeAnchor.utc_fraction_nanoseconds / NSEC_PER_MSEC),
            communication_AppliedTimeAnchor.estimated_uncertainty_microseconds);

    /* Against this setup's fresh clock, before the ClientHello; mbedTLS checks the peer's dates again during the handshake. */
    const int64_t utcSeconds = (int64_t)(communication_AppliedTimeAnchor.utc_seconds + (communication_getAnchorAgeMicroseconds() / USEC_PER_SEC));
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
        /* P25-MAPPING: delivery reuses the connection only while the anchor of its handshake qualifies, so keep it no longer. */
        communication_SecureConnectionAnchorLimitMicroseconds = communication_AppliedTimeAnchor.applied_monotonic_microseconds + COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS;
        communication_restartSecureConnectionIdleDeadline();
    }
    else if(result != -ECANCELED)
    {
        LOG_WRN("Server connection: TLS setup failed (%d, cause %d)", result, (int)cause);
    }

    return result;
}

static int communication_connectSecurely(k_timepoint_t deadline, enum wifi_secure_connection_cause *cause)
{
    int result = wifi_startSecureConnection(deadline);
    bool isPending = (result == 0);
    if(isPending)
    {
        communication_PendingWork |= COMMUNICATION_WORK_SECURE_CONNECTION;
    }
    else
    {
        *cause = (result == -ENOENT) ? WIFI_SECURE_CONNECTION_CAUSE_CONFIGURATION : WIFI_SECURE_CONNECTION_CAUSE_NONE;
    }

    while(isPending)
    {
        /* Short waits only let Start be seen; they never extend the containing setup's deadline. */
        k_timeout_t waitInterval = sys_timepoint_timeout(deadline);
        const k_timeout_t eventCheckInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);

        if(waitInterval.ticks > eventCheckInterval.ticks)
        {
            waitInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);
        }

        result = wifi_waitForSecureConnection(cause, waitInterval);

        communication_updateListeningState();

        bool isDeadlineExpired = false;

        if((result == -EAGAIN) && !communication_ListeningIsActive)
        {
            isDeadlineExpired = sys_timepoint_expired(deadline);
        }

        if(result != -EAGAIN)
        {
            /* Terminal completion: L1_WIFI has already released the operation's resources. */
            communication_PendingWork &= ~COMMUNICATION_WORK_SECURE_CONNECTION;
            isPending = false;
        }
        else if(communication_ListeningIsActive || isDeadlineExpired)
        {
            /* True when Start ended the attempt; false when its deadline expired without a Start. */
            const bool isInterrupted = communication_ListeningIsActive;
            int cancelResult = wifi_cancelSecureConnection();
            if(cancelResult == 0)
            {
                /* The attempt may have completed after the last wait; its connection is abandoned with it, or every later Start is busy. */
                cancelResult = wifi_closeSecureConnection();
            }

            if(cancelResult != 0)
            {
                /* The work stays pending; L1_WIFI keeps Start blocked until release is proven. */
                communication_latchCleanupFault();
                LOG_ERR("WIFI_CLEANUP_FAILURE; secure connection cancel failed (%d), network disabled until restart", cancelResult);
                result = cancelResult;
            }
            else
            {
                communication_PendingWork &= ~COMMUNICATION_WORK_SECURE_CONNECTION;
                if(isInterrupted)
                {
                    result = -ECANCELED;
                    *cause = WIFI_SECURE_CONNECTION_CAUSE_CANCELLED;
                }
                else
                {
                    result = -ETIMEDOUT;
                    *cause = WIFI_SECURE_CONNECTION_CAUSE_TIMEOUT;
                }
            }
            isPending = false;
        }
        else
        {
            /* Still pending with budget left: wait again. */
        }
    }

    return result;
}

static void communication_prepareTransportInIdle(void)
{
    communication_updateListeningState();

    /* Missing prerequisites defer preparation without consuming an attempt. */
    const bool isAdmitted = (communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && wifi_isConnected() && !communication_ListeningIsActive && !communication_CleanupFaultIsLatched;
    const bool isDue = !communication_TransportIsVerified && sys_timepoint_expired(communication_NextPreparationTime);
    if(!isAdmitted || !isDue)
    {
        return;
    }

    const int result = communication_prepareSecureConnection(sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_PREPARATION_TIMEOUT_S)));

    if(result == 0)
    {
        /* Success ends the unavailable episode; a later failure is logged again. */
        communication_ServerConnectionFailureIsLatched = false;
        LOG_INF("Server connection verified");
    }
    else if(!communication_CleanupFaultIsLatched)
    {
        /* Also after Start interrupted the issued attempt: the same gap applies, without an error. */
        communication_NextPreparationTime = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_RETRY_DELAY_S));

        if((result != -ECANCELED) && !communication_ServerConnectionFailureIsLatched)
        {
            communication_ServerConnectionFailureIsLatched = true;
            LOG_ERR("SERVER_CONNECTION_FAILURE (%d); retry in %d s, offline listening stays available", result, COMMUNICATION_SECURE_RETRY_DELAY_S);
            communication_reportFeedback(FEEDBACK_SERVER_CONNECTION_FAILURE);
        }
    }
    else
    {
        /* WIFI_CLEANUP_FAILURE follows the restart policy, not the TLS recovery. */
    }
}

static void communication_closeIdleSecureConnection(void)
{
    bool isIdleDeadlineExpired = false;

    if(communication_SecureConnectionIsRetained && !communication_ListeningIsActive)
    {
        isIdleDeadlineExpired = K_TIMEOUT_EQ(communication_getSecureConnectionRetainTimeout(), K_NO_WAIT);
    }

    if(!communication_SecureConnectionIsRetained || communication_ListeningIsActive || !isIdleDeadlineExpired)
    {
        return;
    }

    const int result = wifi_closeSecureConnection();
    if(result == 0)
    {
        /* Verification stays: the next use opens a new setup instead of a reconnect loop in Idle. */
        communication_SecureConnectionIsRetained = false;
    }
    else
    {
        communication_latchCleanupFault();
        LOG_ERR("WIFI_CLEANUP_FAILURE; idle secure connection close failed (%d), network disabled until restart", result);
    }
}

static bool communication_isRetainedConnectionReusable(void)
{
    /* Listening defers the idle close, so a request right after Stop can find a connection past its keep-alive or clock limit. */
    return (communication_SecureConnectionIsRetained && !K_TIMEOUT_EQ(communication_getSecureConnectionRetainTimeout(), K_NO_WAIT));
}

static void communication_loadRegistration(void)
{
    int identityResult = 0;
    int readResult = 0;

    if(communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED)
    {
        identityResult = wifi_getDeviceIdentifier(communication_PhysicalIdentifier, sizeof(communication_PhysicalIdentifier));

        if(identityResult == 0)
        {
            readResult = storage_read(FHIR_REGISTRATION_RECORD_NAME, communication_RegistrationRecord, sizeof(communication_RegistrationRecord));
        }

        /* -ENOENT: never registered here; -EINVAL: a stored record of another size. Both only need registration. */
        communication_RegistrationIsAvailable = ((identityResult == 0) && ((readResult == 0) || (readResult == -ENOENT) || (readResult == -EINVAL)));

        if(!communication_RegistrationIsAvailable)
        {
            communication_RegistrationFailureIsLatched = true;
            LOG_ERR("DEVICE_REGISTRATION_FAILURE (%d); registration unavailable until restart", (identityResult != 0) ? identityResult : readResult);
            communication_reportFeedback(FEEDBACK_DEVICE_REGISTRATION_FAILURE);
        }
        else if(readResult == 0)
        {
            const int decodeResult = fhir_decodeRegistrationRecord(communication_RegistrationRecord, sizeof(communication_RegistrationRecord), communication_ServerProfile.baseUrl, communication_PhysicalIdentifier, communication_ServerDeviceId, sizeof(communication_ServerDeviceId));

            communication_RegistrationIsReady = (decodeResult == 0);
            communication_publishDeliveryPrerequisites();

            if(communication_RegistrationIsReady)
            {
                LOG_INF("Device registration ready: Device/%s", communication_ServerDeviceId);
            }
            else
            {
                /* -EBADMSG: damaged record; -ESTALE: another server binding or another board. */
                LOG_WRN("Device registration needed: stored record unusable (%d)", decodeResult);
            }
        }
        else
        {
            LOG_DBG("Device registration needed: no usable stored record (%d)", readResult);
        }
    }
}

static void communication_registerInIdle(void)
{
    communication_updateListeningState();

    /* Missing prerequisites defer registration without consuming an attempt. */
    const bool isAdmitted = ((communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && wifi_isConnected() && communication_TransportIsVerified && !communication_ListeningIsActive && !communication_CleanupFaultIsLatched && communication_RegistrationIsAvailable);
    const bool isDue = (!communication_RegistrationIsReady && sys_timepoint_expired(communication_NextRegistrationTime));

    if(isAdmitted && isDue)
    {
        const int result = communication_registerDevice(sys_timepoint_calc(K_SECONDS(COMMUNICATION_REGISTRATION_TIMEOUT_S)));

        if(result == 0)
        {
            /* Success ends the failure episode; a later failure is logged again. */
            communication_RegistrationFailureIsLatched = false;
        }
        else if(!communication_CleanupFaultIsLatched)
        {
            /* Start interrupting the issued attempt does not count, but it waits for the current gap. */
            if(result != -ECANCELED)
            {
                communication_RegistrationFailedAttempts++;
            }

            const int retryDelayDoublings = (communication_RegistrationFailedAttempts > 1) ? (communication_RegistrationFailedAttempts - 1) : 0;
            const int retryDelaySeconds = COMMUNICATION_REGISTRATION_RETRY_DELAY_S << retryDelayDoublings;
            communication_NextRegistrationTime = sys_timepoint_calc(K_SECONDS(retryDelaySeconds));

            /* A reconnect inside the attempt that left the transport unverified starts the preparation gap too. */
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
            else
            {
                /* A later failure of the same episode, or Start interrupted the attempt. */
            }

            if(isFailureEpisodeNew && communication_RegistrationFailureIsLatched)
            {
                communication_reportFeedback(FEEDBACK_DEVICE_REGISTRATION_FAILURE);
            }
        }
        else
        {
            /* WIFI_CLEANUP_FAILURE follows the restart policy, not the registration retry. */
        }
    }
}

static int communication_registerDevice(k_timepoint_t deadline)
{
    int result = 0;

    /* An id whose save failed earlier is saved again without a second POST. */
    if(!communication_RegistrationIsUnsaved)
    {
        result = communication_postDeviceRegistration(deadline);
    }

    if(result == 0)
    {
        result = communication_saveRegistration();
    }

    if(result == 0)
    {
        communication_RegistrationIsReady = true;
        communication_publishDeliveryPrerequisites();
        LOG_INF("Device registration ready: Device/%s", communication_ServerDeviceId);
    }

    return result;
}

static int communication_postDeviceRegistration(k_timepoint_t deadline)
{
    struct wifi_http_request request = {.resourcePath = "Device", .condition = communication_RequestCondition, .body = communication_RequestBody, .bodyLength = 0U};
    size_t conditionLength = 0U;
    enum fhir_response_cause cause = FHIR_RESPONSE_CAUSE_NONE;
    int result = 0;
    const bool isConnectionReusable = communication_isRetainedConnectionReusable();

    if(!isConnectionReusable)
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

    /* A stale retained connection is rebuilt once inside the attempt; the POST is conditional, so sending again is safe. */
    if(result == -ENOTCONN)
    {
        result = communication_prepareSecureConnection(deadline);

        if(result == 0)
        {
            result = communication_exchange(&request, deadline);
        }
    }

    if(result == 0)
    {
        /* An oversized body is unusable, so only the Location can supply the id. */
        const struct fhir_response response = {
            .status = communication_Response.status,
            .location = (communication_Response.hasLocation ? communication_Response.location : NULL),
            .body = (communication_Response.bodyHasOverflowed ? NULL : communication_Response.body),
            .bodyLength = (communication_Response.bodyHasOverflowed ? 0U : communication_Response.bodyLength),
        };
        const int parseResult = fhir_parseDeviceRegistration(&response, communication_ServerProfile.baseUrl, communication_PhysicalIdentifier, communication_ServerDeviceId, sizeof(communication_ServerDeviceId), &cause);

        if(parseResult != 0)
        {
            LOG_WRN("Device registration: response %u not accepted (cause %d)", (unsigned int)communication_Response.status, (int)cause);
            result = -EBADMSG;
        }
    }

    return result;
}

static int communication_saveRegistration(void)
{
    int result = fhir_encodeRegistrationRecord(communication_ServerProfile.baseUrl, communication_PhysicalIdentifier, communication_ServerDeviceId, communication_RegistrationRecord, sizeof(communication_RegistrationRecord));

    if(result == 0)
    {
        result = storage_write(FHIR_REGISTRATION_RECORD_NAME, communication_RegistrationRecord, sizeof(communication_RegistrationRecord));
    }

    /* Never ready without a saved record; the next attempt only repeats the save. */
    communication_RegistrationIsUnsaved = (result != 0);

    if(communication_RegistrationIsUnsaved)
    {
        LOG_WRN("Device registration: record save failed (%d)", result);
    }

    return result;
}

static void communication_restartSecureConnectionIdleDeadline(void)
{
    /* P26-KEEPALIVE; boot admits only server values above the margin. */
    const uint64_t keepAliveMicroseconds = (uint64_t)(communication_ServerProfile.serverKeepAliveSeconds - COMMUNICATION_DEVICE_KEEP_ALIVE_MARGIN_S) * USEC_PER_SEC;

    communication_SecureConnectionIdleDeadline = sys_timepoint_calc(K_MSEC((int64_t)(keepAliveMicroseconds / USEC_PER_MSEC)));
}

static k_timeout_t communication_getSecureConnectionRetainTimeout(void)
{
    const uint64_t nowMicroseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
    const uint64_t anchorRemainingMicroseconds = (nowMicroseconds < communication_SecureConnectionAnchorLimitMicroseconds) ? (communication_SecureConnectionAnchorLimitMicroseconds - nowMicroseconds) : 0U;
    const k_timeout_t untilAnchorLimit = K_MSEC((int64_t)(anchorRemainingMicroseconds / USEC_PER_MSEC));
    const k_timeout_t untilIdleDeadline = sys_timepoint_timeout(communication_SecureConnectionIdleDeadline);

    return (untilIdleDeadline.ticks < untilAnchorLimit.ticks) ? untilIdleDeadline : untilAnchorLimit;
}

static int communication_exchange(const struct wifi_http_request *request, k_timepoint_t deadline)
{
    int result = wifi_startSecureExchange(request, &communication_Response, deadline);
    bool isPending = (result == 0);

    if(isPending)
    {
        communication_PendingWork |= COMMUNICATION_WORK_SECURE_CONNECTION;
    }
    else if(result == -ENOTCONN)
    {
        /* L1_WIFI holds no connection anymore, for example after a release behind a complete response. */
        communication_SecureConnectionIsRetained = false;
    }
    else
    {
        /* Not accepted; the connection state is unchanged. */
    }

    while(isPending)
    {
        /* Short waits only let Start be seen; they never extend the attempt's deadline. */
        k_timeout_t waitInterval = sys_timepoint_timeout(deadline);
        const k_timeout_t eventCheckInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);

        if(waitInterval.ticks > eventCheckInterval.ticks)
        {
            waitInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);
        }

        result = wifi_waitForSecureExchange(waitInterval);

        communication_updateListeningState();

        bool isDeadlineExpired = false;

        if((result == -EAGAIN) && !communication_ListeningIsActive)
        {
            isDeadlineExpired = sys_timepoint_expired(deadline);
        }

        if(result != -EAGAIN)
        {
            /* Terminal completion: L1_WIFI kept the connection or has already released it. */
            communication_PendingWork &= ~COMMUNICATION_WORK_SECURE_CONNECTION;
            communication_SecureConnectionIsRetained = ((result == 0) && communication_Response.keepsConnection);

            if(communication_SecureConnectionIsRetained)
            {
                /* The server counts its keep-alive from the end of this exchange. */
                communication_restartSecureConnectionIdleDeadline();
            }

            isPending = false;
        }
        else if(communication_ListeningIsActive || isDeadlineExpired)
        {
            /* True when Start ended the exchange; false when its deadline expired without a Start. */
            const bool isInterrupted = communication_ListeningIsActive;
            int cancelResult = wifi_cancelSecureConnection();

            if(cancelResult == 0)
            {
                /* The exchange may have completed after the last wait; its connection is abandoned with it. */
                cancelResult = wifi_closeSecureConnection();
            }

            if(cancelResult != 0)
            {
                /* The work stays pending; L1_WIFI keeps Start blocked until release is proven. */
                communication_latchCleanupFault();
                LOG_ERR("WIFI_CLEANUP_FAILURE; secure exchange cancel failed (%d), network disabled until restart", cancelResult);
                result = cancelResult;
            }
            else
            {
                communication_PendingWork &= ~COMMUNICATION_WORK_SECURE_CONNECTION;
                communication_SecureConnectionIsRetained = false;
                result = (isInterrupted ? -ECANCELED : -ETIMEDOUT);
            }

            isPending = false;
        }
        else
        {
            /* Still pending with budget left: wait again. */
        }
    }

    return result;
}

static void communication_publishDeliveryPrerequisites(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);

    communication_WiFiIsConfigured = communication_StoredNetworkIsValid;
    communication_DeliveryIsPossible = (communication_RegistrationIsReady && (communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED));
    (void)memcpy(communication_PublishedServerDeviceId, communication_ServerDeviceId, sizeof(communication_PublishedServerDeviceId));

    k_spin_unlock(&communication_ControlLock, key);
}

static void communication_runDelivery(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const bool isPending = communication_DeliveryIsPending;
    const k_timepoint_t deadline = communication_DeliveryDeadline;

    k_spin_unlock(&communication_ControlLock, key);

    if(isPending)
    {
        /* The attempts end one P23 stop bound before the global deadline, so cancellation and release still fit. */
        k_timeout_t budget = sys_timepoint_timeout(deadline);
        const k_timeout_t reserve = K_MSEC(COMMUNICATION_DELIVERY_CLEANUP_RESERVE_MS);
        const k_timeout_t gap = K_MSEC(COMMUNICATION_DELIVERY_RETRY_GAP_MS);
        enum communication_delivery_outcome outcome = COMMUNICATION_DELIVERY_FAILED;
        bool isStaleConnectionReplaced = false;
        bool isRunning = true;
        int attempts = 0;
        int result = -EAGAIN;

        if(budget.ticks > reserve.ticks)
        {
            budget.ticks -= reserve.ticks;
        }
        else
        {
            budget = K_NO_WAIT;
        }

        const k_timepoint_t end = sys_timepoint_calc(budget);

        communication_ObservationIsFrozen = false;

        /* Freezing sends nothing, so a job whose budget is already used up still ends with the right outcome. */
        (void)communication_freezeObservation();

        while(isRunning)
        {
            /* The thread may have been busy elsewhere, for example in setup: never send after the budget. */
            const bool isBudgetUsedUp = sys_timepoint_expired(end);

            if(isBudgetUsedUp)
            {
                result = -ETIMEDOUT;
                isRunning = false;
            }
            else if(communication_ListeningIsActive)
            {
                /* Start cancelled the job before this attempt: nothing more is sent. */
                result = -ECANCELED;
                isRunning = false;
            }
            else
            {
                result = communication_attemptDelivery(end);
            }

            if(!isRunning)
            {
                /* Budget used up or Start before the next attempt. */
            }
            else if((result == -ENOTCONN) && !isStaleConnectionReplaced)
            {
                /* The retained connection was stale: replaced once per job without counting the attempt. */
                isStaleConnectionReplaced = true;
            }
            else
            {
                attempts++;

                /* No gap that would reach the end of the budget: stop instead. */
                isRunning = ((result != 0) && (result != -EPERM) && (attempts < COMMUNICATION_DELIVERY_ATTEMPTS) && (sys_timepoint_timeout(end).ticks > gap.ticks));

                if(isRunning)
                {
                    /* Start ends the gap and with it the job. */
                    isRunning = (communication_waitForCondition(COMMUNICATION_WAIT_DELAY, gap) == 0);
                }
            }
        }

        if(result == 0)
        {
            outcome = COMMUNICATION_DELIVERY_DELIVERED;
            LOG_INF("Observation delivered: %s (status %u)", communication_Response.location, (unsigned int)communication_Response.status);
        }
        else if(!communication_ObservationIsFrozen)
        {
            /* No qualifying clock anchor ever mapped the measurement end, so nothing was sent. */
            outcome = COMMUNICATION_DELIVERY_NO_CLOCK;
            LOG_ERR("SERVER_CONNECTION_FAILURE (%d); no clock for the measurement end, result not sent", result);
        }
        else
        {
            LOG_ERR("DELIVERY_FAILURE (%d) after %d attempts", result, attempts);
        }

        /* An issued setup that left the transport unverified starts the preparation gap, as in Idle. */
        if(!communication_TransportIsVerified)
        {
            communication_NextPreparationTime = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SECURE_RETRY_DELAY_S));
        }

        key = k_spin_lock(&communication_ControlLock);
        communication_DeliveryOutcome = outcome;
        communication_DeliveryIsPending = false;
        k_spin_unlock(&communication_ControlLock, key);
    }
}

static int communication_attemptDelivery(k_timepoint_t deadline)
{
    struct wifi_http_request request = {.resourcePath = "Observation", .condition = communication_RequestCondition, .body = communication_RequestBody, .bodyLength = 0U};
    const bool isTerminal = (communication_CleanupFaultIsLatched || (communication_ServerProfileState != COMMUNICATION_SERVER_PROFILE_CONFIGURED));
    int setupResult = 0;
    int result = 0;
    bool isConnectionReusable = false;

    if(!isTerminal)
    {
        isConnectionReusable = communication_isRetainedConnectionReusable();
    }

    if(!isTerminal && !isConnectionReusable)
    {
        setupResult = communication_prepareSecureConnection(communication_limitDeadline(deadline, K_MSEC(COMMUNICATION_DELIVERY_SETUP_TIMEOUT_MS)));
    }

    /* After the setup, because its SNTP exchange may only now provide a qualifying anchor. */
    const int freezeResult = communication_freezeObservation();

    if(isTerminal)
    {
        result = -EPERM;
    }
    else if(setupResult != 0)
    {
        /* Certificate validity, a missing server, a cleanup fault and Start cannot be fixed by a retry. */
        const bool isSetupTerminal = ((setupResult == -EACCES) || (setupResult == -ENOENT) || (setupResult == -ECANCELED) || communication_CleanupFaultIsLatched);

        result = (isSetupTerminal ? -EPERM : -EAGAIN);
    }
    else if(freezeResult != 0)
    {
        result = -ENODATA;
    }
    else
    {
        request.bodyLength = communication_RequestBodyLength;

        const int exchangeResult = communication_exchange(&request, communication_limitDeadline(deadline, K_MSEC(COMMUNICATION_DELIVERY_RECEIPT_TIMEOUT_MS)));

        if(exchangeResult == -ENOTCONN)
        {
            result = -ENOTCONN;
        }
        else if((exchangeResult == -ECANCELED) || communication_CleanupFaultIsLatched)
        {
            result = -EPERM;
        }
        else if(exchangeResult != 0)
        {
            result = -EAGAIN;
        }
        else
        {
            const enum fhir_response_cause cause = fhir_classifyStatus(communication_Response.status);

            if(cause == FHIR_RESPONSE_CAUSE_NONE)
            {
                result = 0;
            }
            else if(cause == FHIR_RESPONSE_CAUSE_SERVER_ERROR)
            {
                result = -EAGAIN;
            }
            else
            {
                result = -EPERM;
            }
        }

        if(result != 0)
        {
            LOG_WRN("Observation attempt failed (exchange %d, status %u)", exchangeResult, (unsigned int)communication_Response.status);
        }
    }

    return result;
}

static int communication_freezeObservation(void)
{
    size_t conditionLength = 0U;
    int result = 0;

    if(!communication_ObservationIsFrozen)
    {
        if(!communication_DeliveryUtcEndIsFrozen)
        {
            /* Only the thread writes the anchor and the pending job, so no lock is needed here. */
            communication_DeliveryUtcEndIsFrozen = (communication_mapMeasurementEndTime(communication_Delivery.measurementEndMonotonicMicroseconds, &communication_DeliveryUtcEnd) == 0);
        }

        result = (communication_DeliveryUtcEndIsFrozen ? 0 : -ENODATA);

        if(result == 0)
        {
            /* No patient reference is supplied, so Observation.subject is omitted. */
            const struct fhir_observation observation = {
                .serverDeviceId = communication_DeliveryServerDeviceId,
                .measurementEndUtcSeconds = (uint64_t)communication_DeliveryUtcEnd.tv_sec,
                .measurementEndUtcMilliseconds = (uint16_t)(communication_DeliveryUtcEnd.tv_nsec / (long)NSEC_PER_MSEC),
                .patientReference = NULL,
                .kind = ((communication_Delivery.kind == COMMUNICATION_DELIVERY_POOR_SIGNAL) ? FHIR_OBSERVATION_KIND_POOR_SIGNAL : FHIR_OBSERVATION_KIND_HEART_RATE),
                .heartRateScaled = communication_Delivery.heartRateScaled,
                .heartRateDecimalPlaces = communication_Delivery.heartRateDecimalPlaces,
            };

            result = fhir_buildObservation(&observation, communication_RequestBody, sizeof(communication_RequestBody), &communication_RequestBodyLength);

            if(result == 0)
            {
                result = fhir_buildObservationCondition(&observation, communication_RequestCondition, sizeof(communication_RequestCondition), &conditionLength);
            }

            /* Every later attempt sends exactly these bytes. */
            communication_ObservationIsFrozen = (result == 0);
        }
    }

    return result;
}

static k_timepoint_t communication_limitDeadline(k_timepoint_t deadline, k_timeout_t limit)
{
    k_timeout_t remaining = sys_timepoint_timeout(deadline);

    if(remaining.ticks > limit.ticks)
    {
        remaining = limit;
    }

    return sys_timepoint_calc(remaining);
}

static k_timeout_t communication_timeUntilTransportDuty(k_timeout_t limit)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    const bool isDeliveryPending = communication_DeliveryIsPending;

    k_spin_unlock(&communication_ControlLock, key);

    /* A submitted job starts at once. */
    k_timeout_t timeout = (isDeliveryPending ? K_NO_WAIT : limit);

    if(communication_SecureConnectionIsRetained)
    {
        const k_timeout_t untilClose = communication_getSecureConnectionRetainTimeout();
        if(untilClose.ticks < timeout.ticks)
        {
            timeout = untilClose;
        }
    }

    bool isConnectedForPreparation = false;

    if((communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && !communication_TransportIsVerified)
    {
        isConnectedForPreparation = wifi_isConnected();
    }

    /* Only while preparation could run; otherwise an expired retry time would wake the thread at once, again and again. */
    if((communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && !communication_TransportIsVerified && isConnectedForPreparation)
    {
        const k_timeout_t untilPreparation = sys_timepoint_timeout(communication_NextPreparationTime);
        if(untilPreparation.ticks < timeout.ticks)
        {
            timeout = untilPreparation;
        }
    }

    bool isConnectedForRegistration = false;

    if((communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && communication_RegistrationIsAvailable && !communication_RegistrationIsReady && communication_TransportIsVerified)
    {
        isConnectedForRegistration = wifi_isConnected();
    }

    /* Only while registration could run, for the same reason. */
    if((communication_ServerProfileState == COMMUNICATION_SERVER_PROFILE_CONFIGURED) && communication_RegistrationIsAvailable && !communication_RegistrationIsReady && communication_TransportIsVerified && isConnectedForRegistration)
    {
        const k_timeout_t untilRegistration = sys_timepoint_timeout(communication_NextRegistrationTime);

        if(untilRegistration.ticks < timeout.ticks)
        {
            timeout = untilRegistration;
        }
    }

    return timeout;
}

static uint64_t communication_getAnchorAgeMicroseconds(void)
{
    return k_ticks_to_us_floor64((uint64_t)k_uptime_ticks()) - communication_AppliedTimeAnchor.applied_monotonic_microseconds;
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

static int communication_synchronizeTime(k_timepoint_t deadline)
{
    const bool isExpiredBeforeStart = sys_timepoint_expired(deadline);

    if(isExpiredBeforeStart)
    {
        return -ETIMEDOUT;
    }

    int result = 0;
    bool isPending = false;
    struct normalised_time sample = {0};
    /* Apply output; published only on success. */
    struct applied_time_anchor candidateAnchor = {0};

    communication_updateListeningState();

    bool isConnected = false;

    if(!communication_CleanupFaultIsLatched && !communication_ListeningIsActive)
    {
        isConnected = wifi_isConnected();
    }

    if(communication_CleanupFaultIsLatched)
    {
        result = -ENETDOWN;
    }
    else if(communication_ListeningIsActive)
    {
        result = -ECANCELED;
    }
    else if(!isConnected)
    {
        result = -ENOTCONN;
    }
    else
    {
        result = wifi_startTimeSynchronization(COMMUNICATION_PUBLIC_NTP_SERVER);
        isPending = (result == 0);
        if(isPending)
        {
            communication_PendingWork |= COMMUNICATION_WORK_TIME_SYNCHRONIZATION;
        }

        while(isPending)
        {
            /* Short waits only let Start be seen; they never extend the containing setup's deadline. */
            k_timeout_t waitInterval = sys_timepoint_timeout(deadline);
            const k_timeout_t eventCheckInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);

            if(waitInterval.ticks > eventCheckInterval.ticks)
            {
                waitInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);
            }

            result = wifi_waitForTimeSynchronization(&sample, waitInterval);

            communication_updateListeningState();

            bool isDeadlineExpired = false;

            if((result == -EAGAIN) && !communication_ListeningIsActive)
            {
                isDeadlineExpired = sys_timepoint_expired(deadline);
            }

            if(result != -EAGAIN)
            {
                /* Terminal completion: L1_WIFI has already released the operation's resources. */
                communication_PendingWork &= ~COMMUNICATION_WORK_TIME_SYNCHRONIZATION;
                isPending = false;
            }
            else if(communication_ListeningIsActive || isDeadlineExpired)
            {
                /* True when Start ended the attempt; false when its deadline expired without a Start. */
                bool isInterrupted = communication_ListeningIsActive;
                int cancelResult = wifi_cancelTimeSynchronization();

                if(cancelResult != 0)
                {
                    /* The work stays pending and the hostname borrowed; it is a string literal, so it outlives the fault. */
                    communication_latchCleanupFault();
                    LOG_ERR("WIFI_CLEANUP_FAILURE; time synchronization cancel failed (%d), network disabled until restart", cancelResult);
                    result = cancelResult;
                }
                else
                {
                    communication_PendingWork &= ~COMMUNICATION_WORK_TIME_SYNCHRONIZATION;
                    if(isInterrupted)
                    {
                        result = -ECANCELED;
                    }
                    else
                    {
                        result = -ETIMEDOUT;
                    }
                }
                isPending = false;
            }
            else
            {
                /* Still pending with budget left: wait again. */
            }
        }

        if(result == 0)
        {
            bool isDeadlineExpired = false;

            if(!communication_ListeningIsActive)
            {
                isDeadlineExpired = sys_timepoint_expired(deadline);
            }

            /* The lease is withdrawn only after this thread acknowledges Stopped, so applying now is still under it. */
            if(communication_ListeningIsActive)
            {
                result = -ECANCELED;
            }
            else if(isDeadlineExpired)
            {
                result = -ETIMEDOUT;
            }
            else if(sample.estimated_uncertainty_microseconds > COMMUNICATION_TIME_UNCERTAINTY_BUDGET_MICROSECONDS)
            {
                result = -ERANGE;
            }
            else
            {
                result = wifi_applyTimeSynchronization(&sample, &candidateAnchor);
                if(result == 0)
                {
                    /* Delivery admission maps a measurement end with this anchor. */
                    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
                    communication_AppliedTimeAnchor = candidateAnchor;
                    communication_AppliedTimeAnchorIsValid = true;
                    k_spin_unlock(&communication_ControlLock, key);
                }
            }
        }
    }

    return result;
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

    const struct applied_time_anchor *anchor = &communication_AppliedTimeAnchor;
    const bool isAfterAnchor = (measurementEndMonotonicMicroseconds >= anchor->applied_monotonic_microseconds);
    const uint64_t distanceMicroseconds = isAfterAnchor ? (measurementEndMonotonicMicroseconds - anchor->applied_monotonic_microseconds)
                                                        : (anchor->applied_monotonic_microseconds - measurementEndMonotonicMicroseconds);

    if(distanceMicroseconds > COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS)
    {
        return -ERANGE;
    }

    const uint64_t distanceSeconds = distanceMicroseconds / USEC_PER_SEC;
    const uint32_t distanceNanoseconds = (uint32_t)((distanceMicroseconds % USEC_PER_SEC) * NSEC_PER_USEC);
    uint64_t seconds = anchor->utc_seconds;
    uint32_t nanoseconds = anchor->utc_fraction_nanoseconds;

    if(isAfterAnchor)
    {
        seconds += distanceSeconds;
        nanoseconds += distanceNanoseconds;
        if(nanoseconds >= NSEC_PER_SEC)
        {
            nanoseconds -= NSEC_PER_SEC;
            seconds++;
        }
    }
    else
    {
        uint64_t subtractedSeconds = distanceSeconds;
        if(nanoseconds < distanceNanoseconds)
        {
            nanoseconds += NSEC_PER_SEC;
            subtractedSeconds++;
        }
        nanoseconds -= distanceNanoseconds;

        if(subtractedSeconds > seconds)
        {
            return -ERANGE;
        }
        seconds -= subtractedSeconds;
    }

    const uint64_t largestTimeSeconds = (uint64_t)SYS_TIME_T_MAX;

    if(seconds > largestTimeSeconds)
    {
        return -ERANGE;
    }

    utcEnd->tv_sec = (time_t)seconds;
    utcEnd->tv_nsec = (long)nanoseconds;

    return 0;
}

static int communication_waitForCondition(enum communication_wait_target target, k_timeout_t timeout)
{
    k_timepoint_t deadline = sys_timepoint_calc(timeout);
    int result = 0;
    bool isWaiting = true;

    while(isWaiting)
    {
        result = communication_checkWaitTarget(target, deadline);
        isWaiting = (result == -EAGAIN) && !sys_timepoint_expired(deadline);
        if(isWaiting)
        {
            communication_pauseBeforeNextCheck(target, deadline);
        }
    }

    /* Join or scan result from the radio. */
    bool isRadioWait = (target == COMMUNICATION_WAIT_CONNECTION) || (target == COMMUNICATION_WAIT_SCAN_LIST);
    if(isRadioWait && (result == -EAGAIN))
    {
        result = -ETIMEDOUT;
    }

    return result;
}

static int communication_checkWaitTarget(enum communication_wait_target target, k_timepoint_t deadline)
{
    int result = -EAGAIN;
    /* Start ends this wait early. */
    bool isStoppedByStart = (target == COMMUNICATION_WAIT_DELAY) || (target == COMMUNICATION_WAIT_CONNECTION) || (target == COMMUNICATION_WAIT_SCAN_LIST);

    if(isStoppedByStart)
    {
        (void)k_sem_take(&communication_ControlChanged, K_NO_WAIT);
        communication_updateListeningState();
    }

    if(isStoppedByStart && communication_ListeningIsActive)
    {
        result = -ECANCELED;
    }
    else
    {
        switch(target)
        {
        case COMMUNICATION_WAIT_CONTROL_EVENT:
            (void)k_sem_take(&communication_ControlChanged, sys_timepoint_timeout(deadline));
            communication_updateListeningState();
            result = 0;
            break;
        case COMMUNICATION_WAIT_DELAY:
        {
            const bool isDelayOver = sys_timepoint_expired(deadline);

            if(isDelayOver)
            {
                result = 0;
            }
            break;
        }
        case COMMUNICATION_WAIT_CONNECTION:
            result = wifi_waitForConnection(K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS));
            break;
        case COMMUNICATION_WAIT_SCAN_LIST:
            result = wifi_waitForScanResult(communication_ScanList, WIFI_SCAN_LIST_SIZE, K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS));
            if(result >= 0)
            {
                communication_ScanCount = (size_t)result;
                result = 0;
            }
            break;
        case COMMUNICATION_WAIT_WIFI_STOP:
        {
            k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
            /* Start has a stopped or offline network acknowledgement. */
            bool isStopped = communication_ListeningIsRequested &&
                             ((communication_State == COMMUNICATION_STATE_STOPPED) ||
                              (communication_State == COMMUNICATION_STATE_OFFLINE));
            k_spin_unlock(&communication_ControlLock, key);
            if(isStopped)
            {
                result = 0;
            }
            break;
        }
        default:
            result = -EINVAL;
            break;
        }
    }

    return result;
}

static void communication_pauseBeforeNextCheck(enum communication_wait_target target, k_timepoint_t deadline)
{
    k_timeout_t remaining = sys_timepoint_timeout(deadline);

    if(target == COMMUNICATION_WAIT_DELAY)
    {
        /* Every control event wakes the delay, so a Start is seen at once. */
        (void)k_sem_take(&communication_ControlChanged, remaining);
    }
    else if(target == COMMUNICATION_WAIT_WIFI_STOP)
    {
        const bool isUnlimited = K_TIMEOUT_EQ(remaining, K_FOREVER);
        const k_timeout_t eventCheckInterval = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);

        if(isUnlimited || (remaining.ticks > eventCheckInterval.ticks))
        {
            remaining = K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS);
        }
        (void)k_sleep(remaining);
    }
    else
    {
        /* Join and scan checks already waited for the radio. */
    }
}

static void communication_updateListeningState(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    communication_ListeningIsActive = communication_ListeningIsRequested;
    k_spin_unlock(&communication_ControlLock, key);
}

static bool communication_isSetupRequested(void)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
    bool isRequested = communication_SetupIsRequested;

    k_spin_unlock(&communication_ControlLock, key);

    return isRequested;
}

static void communication_setState(enum communication_state state)
{
    k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);

    communication_State = state;

    if(state == COMMUNICATION_STATE_SETUP)
    {
        /* Setup opens now, so a hold before this point is handled. */
        communication_SetupIsRequested = false;
    }

    k_spin_unlock(&communication_ControlLock, key);
}

static void communication_stopWiFiWork(void)
{
    if(communication_CleanupFaultIsLatched)
    {
        return;
    }

    const size_t workCount = ARRAY_SIZE(communication_WorkList);

    for(size_t index = 0U; index < workCount; index++)
    {
        const struct communication_work *work = &communication_WorkList[index];
        const bool isWorkPending = ((communication_PendingWork & work->bit) != 0U);

        if(isWorkPending)
        {
            int result = work->stop();
            if(result == 0)
            {
                communication_PendingWork &= ~work->bit;
            }
        }
    }
    if(communication_PendingWork != 0U)
    {
        communication_latchCleanupFault();
        LOG_ERR("WIFI_CLEANUP_FAILURE; pending services 0x%x, network disabled until restart", communication_PendingWork);
    }
}

static int communication_retry(int (*tryOnce)(const struct wifi_network *network), const struct wifi_network *network, int attempts, uint32_t workBit, const char *name)
{
    int result = -ETIMEDOUT;
    int attempt = 0;
    bool isRetryDue = attempts > 0;

    while(isRetryDue)
    {
        (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT, K_NO_WAIT);

        if(communication_ListeningIsActive)
        {
            result = -ECANCELED;
        }
        else
        {
            attempt++;
            /* Count the attempt, so a resumed boot join uses only the remaining ones. */
            if(communication_BootJoinIsPending && (tryOnce == communication_tryConnect))
            {
                communication_BootAttemptsUsed++;
            }
            result = tryOnce(network);
        }

        if((result != 0) && (result != -ECANCELED))
        {
            LOG_WRN("%s attempt %d/%d failed (%d)", name, attempt, attempts, result);
        }

        /* Do not start again while the driver may still work on the last attempt. */
        isRetryDue = (result != 0) && (result != -ECANCELED) && ((communication_PendingWork & workBit) == 0U) && (attempt < attempts);

        if(isRetryDue)
        {
            (void)communication_waitForCondition(COMMUNICATION_WAIT_DELAY, K_SECONDS(COMMUNICATION_RETRY_DELAY_S));

            if(communication_ListeningIsActive)
            {
                result = -ECANCELED;
                isRetryDue = false;
            }
        }
    }

    return result;
}

static int communication_tryConnect(const struct wifi_network *network)
{
    int result = wifi_connect(network);

    if(result == 0)
    {
        communication_PendingWork |= COMMUNICATION_WORK_CONNECTION;
        result = communication_waitForCondition(COMMUNICATION_WAIT_CONNECTION, K_SECONDS(COMMUNICATION_CONNECT_TIMEOUT_S));

        int cleanup = 0;

        if(result != 0)
        {
            cleanup = wifi_disconnect();
        }

        if(cleanup == 0)
        {
            communication_PendingWork &= ~COMMUNICATION_WORK_CONNECTION;
        }
        else
        {
            result = cleanup;
        }
    }

    return result;
}

static int communication_tryScan(const struct wifi_network *network)
{
    ARG_UNUSED(network);

    int result = wifi_startScan();

    if(result == 0)
    {
        communication_PendingWork |= COMMUNICATION_WORK_SCAN;
        result = communication_waitForCondition(COMMUNICATION_WAIT_SCAN_LIST, K_SECONDS(COMMUNICATION_SCAN_TIMEOUT_S));

        int cleanup = 0;

        /* Only an interrupted or timed-out scan can still run in the driver. */
        if((result == -ECANCELED) || (result == -ETIMEDOUT))
        {
            cleanup = wifi_cancelScan();
        }

        if(cleanup == 0)
        {
            communication_PendingWork &= ~COMMUNICATION_WORK_SCAN;
        }
        else
        {
            result = cleanup;
        }
    }

    return result;
}

static int communication_connectToNetwork(const struct wifi_network *network, int attempts)
{
    int result = communication_retry(communication_tryConnect, network, attempts, COMMUNICATION_WORK_CONNECTION, "Connect");

    if(result == 0)
    {
        char address[WIFI_ADDRESS_SIZE];

        communication_RecoveryIsAllowed = true;

        const bool isAddressKnown = (wifi_getAddress(address, sizeof(address)) == 0);

        if(isAddressKnown)
        {
            LOG_DBG("Wi-Fi address %s", address);
        }
    }

    return result;
}

static int communication_scanNetworks(void)
{
    int result = communication_retry(communication_tryScan, NULL, COMMUNICATION_SCAN_ATTEMPTS, COMMUNICATION_WORK_SCAN, "Scan");

    if(result == 0)
    {
        portal_setNetworks(communication_ScanList, communication_ScanCount);
    }

    return result;
}

static void communication_runSetup(void)
{
    communication_BootJoinIsPending = false;
    communication_setState(COMMUNICATION_STATE_SETUP);
    LOG_DBG("Wi-Fi setup: scanning");
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);

    /* Scan before the hotspot opens, so the list is ready when the operator's phone joins. */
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
        enum communication_setup_result outcome = communication_servePage(&error);

        communication_closeSetup(outcome, error);

        /* After closing, so the preparation no longer shares the radio with the setup hotspot. */
        if(outcome == COMMUNICATION_SETUP_CONNECTED)
        {
            communication_prepareTransportInIdle();
            communication_registerInIdle();
        }
    }
    else
    {
        portal_setStatus(PORTAL_STATUS_CLOSING, result);
    }

    /* Also stops services that started before a failure. */
    communication_stopWiFiWork();

    communication_setState(COMMUNICATION_STATE_RUNNING);
}

static int communication_startService(uint32_t workBit, int (*start)(void))
{
    int result = -ECANCELED;

    (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT, K_NO_WAIT);

    if(!communication_ListeningIsActive)
    {
        /* Set before the start, so a partly started service is stopped too. */
        communication_PendingWork |= workBit;
        result = start();
    }

    return result;
}

static int communication_openSetup(void)
{
    portal_setStatus(PORTAL_STATUS_SELECTING, 0);

    int result = communication_startService(COMMUNICATION_WORK_HOTSPOT, wifi_startHotspot);

    if(result == 0)
    {
        result = communication_startService(COMMUNICATION_WORK_DHCP, wifi_startDHCPServer);
    }

    if(result == 0)
    {
        result = communication_startService(COMMUNICATION_WORK_PORTAL, portal_start);
    }

    if(result == 0)
    {
        LOG_INF("Wi-Fi setup open: join the hotspot and open http://%s", WIFI_HOTSPOT_ADDRESS);
        communication_reportFeedback(FEEDBACK_PORTAL_OPEN);
    }
    else if(result != -ECANCELED)
    {
        LOG_ERR("HOTSPOT_START_FAILURE (%d); hold the button 2 s to retry", result);
        communication_reportFeedback(FEEDBACK_HOTSPOT_START_FAILURE);
    }
    else
    {
        /* Listening started. */
    }

    return result;
}

static enum communication_setup_result communication_servePage(int *error)
{
    k_timepoint_t idleDeadline = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SETUP_INACTIVITY_TIMEOUT_S));
    enum communication_setup_result outcome = COMMUNICATION_SETUP_RUNNING;

    *error = 0;

    while(outcome == COMMUNICATION_SETUP_RUNNING)
    {
        (void)communication_waitForCondition(COMMUNICATION_WAIT_CONTROL_EVENT, K_NO_WAIT);

        bool isIdleDeadlineExpired = false;

        if(!communication_ListeningIsActive)
        {
            isIdleDeadlineExpired = sys_timepoint_expired(idleDeadline);
        }

        if(communication_ListeningIsActive)
        {
            outcome = COMMUNICATION_SETUP_INTERRUPTED;
        }
        else if(isIdleDeadlineExpired)
        {
            LOG_DBG("Wi-Fi setup: no activity for 5 min");

            outcome = COMMUNICATION_SETUP_CANCELLED;
        }
        else
        {
            const bool isRequestReceived = (portal_waitForRequest(&communication_PageRequest, K_MSEC(COMMUNICATION_EVENT_CHECK_INTERVAL_MS)) == 0);

            if(isRequestReceived)
            {
                outcome = communication_handlePageRequest(error);

                /* Restart the timer after the request is done, so it does not run during a join or scan. */
                idleDeadline = sys_timepoint_calc(K_SECONDS(COMMUNICATION_SETUP_INACTIVITY_TIMEOUT_S));
            }
            else
            {
                /* No request in this interval. */
            }
        }
    }

    return outcome;
}

static enum communication_setup_result communication_handlePageRequest(int *error)
{
    enum communication_setup_result outcome = COMMUNICATION_SETUP_RUNNING;
    int result = 0;

    switch(communication_PageRequest.type)
    {
    case PORTAL_REQUEST_CANCEL:
        outcome = COMMUNICATION_SETUP_CANCELLED;
        break;

    case PORTAL_REQUEST_ACTIVITY:
        /* Only restarts the inactivity timer. */
        break;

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
            outcome = COMMUNICATION_SETUP_CONNECTED;
        }

        if((result != 0) && (result != -ECANCELED))
        {
            /* Update the list; the page keeps showing the cause of the failed join. */
            result = communication_scanNetworks();
        }

        break;

    default:
        break;
    }

    if(result == -ECANCELED)
    {
        outcome = COMMUNICATION_SETUP_INTERRUPTED;
    }

    if((result != 0) && (result != -ECANCELED))
    {
        /* Only a failed scan gets here; setup cannot continue without a list. */
        *error = result;
        outcome = COMMUNICATION_SETUP_FAILED;
    }

    return outcome;
}

static int communication_handleConnectRequest(void)
{
    struct wifi_network *network = &communication_PageRequest.network;
    const bool isNetworkValid = wifi_isValidNetwork(network);

    if(!isNetworkValid)
    {
        portal_setStatus(PORTAL_STATUS_CONNECT_FAILED, -EINVAL);
        (void)memset(network->password, 0, sizeof(network->password));
        return -EINVAL;
    }

    LOG_DBG("Wi-Fi setup: joining \"%s\"", network->name);
    communication_reportFeedback(FEEDBACK_WIFI_CONNECTING);
    portal_setStatus(PORTAL_STATUS_CONNECTING, 0);

    /* The hotspot stays open, so the operator's browser can follow the status during the join. */
    int result = communication_connectToNetwork(network, COMMUNICATION_PAGE_CONNECT_ATTEMPTS);

    if(result == 0)
    {
        communication_saveNetwork(network);
    }
    else
    {
        communication_discardPageRequests();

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
        /* Let the page show the result. Requests stay unread meanwhile. */
        (void)communication_waitForCondition(COMMUNICATION_WAIT_DELAY, K_SECONDS(COMMUNICATION_RESULT_DISPLAY_S));
    }

    return result;
}

static void communication_saveNetwork(const struct wifi_network *network)
{
    int result = 0;
    int attempt = 0;
    char address[WIFI_ADDRESS_SIZE];

    /* A flash write is short, so it finishes even if listening starts. */
    do
    {
        attempt++;
        result = storage_write(COMMUNICATION_NETWORK_RECORD, network, sizeof(*network));

        if(result != 0)
        {
            LOG_WRN("Save attempt %d/%d failed (%d)", attempt, COMMUNICATION_SAVE_ATTEMPTS, result);
        }
    } while((result != 0) && (attempt < COMMUNICATION_SAVE_ATTEMPTS));

    /* The user needs the address to find the device on the clinic network. */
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
        /* The connection stays; flash keeps the previous record. */
        LOG_ERR("WIFI_SETTINGS_SAVE_FAILURE (%d); network not saved", result);
        communication_reportFeedback(FEEDBACK_WIFI_SETTINGS_SAVE_FAILURE);
        portal_setStatus(PORTAL_STATUS_SAVE_FAILED, result);
    }

    /* Reconnect to the joined network, also when it could not be saved. */
    communication_StoredNetwork = *network;
    communication_StoredNetworkIsValid = true;
    communication_RecoveryIsAllowed = true;
    communication_publishDeliveryPrerequisites();
}

static void communication_discardPageRequests(void)
{
    bool isRequestReceived = (portal_waitForRequest(&communication_PageRequest, K_NO_WAIT) == 0);

    while(isRequestReceived)
    {
        (void)memset(communication_PageRequest.network.password,
                     0,
                     sizeof(communication_PageRequest.network.password));

        isRequestReceived = (portal_waitForRequest(&communication_PageRequest, K_NO_WAIT) == 0);
    }
}

static void communication_closeSetup(enum communication_setup_result outcome, int error)
{
    if(outcome == COMMUNICATION_SETUP_FAILED)
    {
        LOG_ERR("SCAN_FAILURE (%d); closing setup, hold the button 2 s to retry", error);
        communication_reportFeedback(FEEDBACK_SCAN_FAILURE);
    }

    portal_setStatus(PORTAL_STATUS_CLOSING, error);

    /* Joined results have already been displayed; Start must not add a notice delay. */
    if((outcome == COMMUNICATION_SETUP_CANCELLED) || (outcome == COMMUNICATION_SETUP_FAILED))
    {
        (void)communication_waitForCondition(COMMUNICATION_WAIT_DELAY, K_SECONDS(COMMUNICATION_CLOSE_NOTICE_DISPLAY_S));
    }

    communication_stopWiFiWork();

    LOG_DBG("Wi-Fi setup closed (%d)", outcome);
    communication_reportFeedback(FEEDBACK_NONE);
}

static void communication_reportFeedback(enum feedback_code code)
{
    if(communication_FeedbackHandler != NULL)
    {
        communication_FeedbackHandler(code);
    }
}

/** @} */
