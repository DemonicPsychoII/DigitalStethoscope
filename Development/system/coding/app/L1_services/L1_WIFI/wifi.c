/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_WIFI
 * @{
 * @file
 * Implementation of the L1_WIFI module: station, setup hotspot with DHCP,
 * and SNTP time synchronization.
 */

#include "wifi.h"
#include "wifi_dns.h"

#include <esp_mac.h>
#include <esp_wifi.h>

#include <ctype.h>
#include <errno.h>
#include <string.h>
#include <time.h>

#include <zephyr/logging/log.h>
#include <zephyr/net/dhcpv4_server.h>
#include <zephyr/net/net_event.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_ip.h>
#include <zephyr/net/net_mgmt.h>
#include <zephyr/net/sntp.h>
#include <zephyr/net/socket.h>
#include <zephyr/net/wifi_mgmt.h>
#include <zephyr/sys/clock.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/timeutil.h>

#define WIFI_EVENT_CONNECTED            BIT(0)
#define WIFI_EVENT_FAILED               BIT(1)
#define WIFI_EVENT_SCAN_DONE            BIT(2)
#define WIFI_EVENT_DISCONNECTED         BIT(3)
#define WIFI_EVENT_TIME_SYNCHRONIZED    BIT(4)
#define WIFI_EVENT_TIME_SERVER_RESOLVED BIT(5)
#define WIFI_EVENT_DHCP_SERVER_STOPPED  BIT(6)
#define WIFI_EVENT_HOTSPOT_STOPPED      BIT(7)

#define WIFI_TIME_SYNCHRONIZATION_STACK_SIZE           (3072)
#define WIFI_TIME_SYNCHRONIZATION_PRIORITY             (10)
#define WIFI_TIME_SYNCHRONIZATION_CANCEL_TIMEOUT_MS    (1000)
#define WIFI_TIME_SYNCHRONIZATION_OPERATION_TIMEOUT_MS (10000)
#define WIFI_TIME_SYNCHRONIZATION_POLL_INTERVAL_MS     (100)
#define WIFI_SNTP_PORT                                 (123)
#define WIFI_SNTP_HEADER_SIZE                          (2)
#define WIFI_SNTP_LEAP_INDICATOR_SHIFT                 (6)
#define WIFI_SNTP_LEAP_INDICATOR_ALARM                 (3)
#define WIFI_SNTP_STRATUM_MINIMUM                      (1)
#define WIFI_SNTP_STRATUM_MAXIMUM                      (15)

#define WIFI_SCAN_CANCEL_TIMEOUT_MS  (1000)
#define WIFI_SERVICE_STOP_TIMEOUT_MS (1000)
#define WIFI_SERVICE_STOP_STACK_SIZE (4096)
#define WIFI_SERVICE_STOP_PRIORITY   (10)

#define WIFI_LINK_LAYER_EVENTS    (NET_EVENT_WIFI_CONNECT_RESULT | NET_EVENT_WIFI_DISCONNECT_RESULT | NET_EVENT_WIFI_SCAN_RESULT | NET_EVENT_WIFI_SCAN_DONE)
#define WIFI_NETWORK_LAYER_EVENTS (NET_EVENT_IPV4_ADDR_ADD | NET_EVENT_IPV4_ADDR_DEL)

#define WIFI_HOTSPOT_NETMASK          "255.255.255.0"
#define WIFI_HOTSPOT_POOL_START       (10)
#define WIFI_HOTSPOT_NAME_SIZE        (sizeof("Stetho-XXXXXXXXXXXX"))
#define WIFI_DEVICE_IDENTIFIER_PREFIX "stetho-"
#define WIFI_MAC_SIZE                 (6U)
#define WIFI_MAC_MULTICAST_BIT        (0x01U)

enum wifi_time_synchronization_state
{
    WIFI_TIME_SYNCHRONIZATION_IDLE,
    WIFI_TIME_SYNCHRONIZATION_PENDING,
    WIFI_TIME_SYNCHRONIZATION_CANCELLING,
    WIFI_TIME_SYNCHRONIZATION_COMPLETED,
};

struct wifi_service_stop
{
    struct k_work work;
    uint32_t completedEvent;
    int result;
};

LOG_MODULE_REGISTER(wifi, LOG_LEVEL_INF);

static bool wifi_isTimeSynchronizationCurrent(uint32_t generation);

static struct net_if *wifi_StationInterface;
static struct net_if *wifi_HotspotInterface;
static struct net_mgmt_event_callback wifi_LinkLayerCallback;
static struct net_mgmt_event_callback wifi_NetworkLayerCallback;
static atomic_t wifi_FailureCause;
static struct wifi_scan_entry wifi_ScanList[WIFI_SCAN_LIST_SIZE];
static int wifi_ScanSignalStrength[WIFI_SCAN_LIST_SIZE];
static size_t wifi_ScanCount;
static struct k_spinlock wifi_ScanLock;
static bool wifi_ScanIsRunning;
static bool wifi_ScanResultsAreAccepted;
static atomic_t wifi_DisconnectIsPending;
static atomic_t wifi_StationIsActive;
static atomic_t wifi_ConnectionIsRequested;

K_EVENT_DEFINE(wifi_Events);
K_MUTEX_DEFINE(wifi_TimeSynchronizationLock);

static enum wifi_time_synchronization_state wifi_TimeSynchronizationState;
static int wifi_TimeSynchronizationResult;
static struct normalised_time wifi_TimeSynchronizationSample;
static uint32_t wifi_TimeSynchronizationGeneration;
static const char *wifi_TimeServerHostname;

static struct wifi_dns_lookup wifi_TimeServerLookup = {
    .lock = &wifi_TimeSynchronizationLock,
    .events = &wifi_Events,
    .resolvedEvent = WIFI_EVENT_TIME_SERVER_RESOLVED,
    .isCurrent = wifi_isTimeSynchronizationCurrent,
};
static bool wifi_TimeSynchronizationIsClaimed;

static struct sntp_ctx wifi_TimeSynchronizationContext;
static bool wifi_TimeSynchronizationSocketIsOpen;

K_THREAD_STACK_DEFINE(wifi_TimeSynchronizationStack, WIFI_TIME_SYNCHRONIZATION_STACK_SIZE);
static struct k_work_q wifi_TimeSynchronizationQueue;
static struct k_work wifi_TimeSynchronizationWork;

/* Blocking DHCPv4 server and ESP32 AP disable calls run outside the caller's thread. */
K_THREAD_STACK_DEFINE(wifi_ServiceStopStack, WIFI_SERVICE_STOP_STACK_SIZE);
static struct k_work_q wifi_ServiceStopQueue;
static struct wifi_service_stop wifi_DHCPServerStop = {.completedEvent = WIFI_EVENT_DHCP_SERVER_STOPPED};
static struct wifi_service_stop wifi_HotspotStop = {.completedEvent = WIFI_EVENT_HOTSPOT_STOPPED};

static int wifi_mapFailure(int status)
{
    switch(status)
    {
    case WIFI_STATUS_CONN_WRONG_PASSWORD:
        return -EACCES;
    case WIFI_STATUS_CONN_AP_NOT_FOUND:
        return -ENOENT;
    case WIFI_STATUS_CONN_TIMEOUT:
        return -ETIMEDOUT;
    default:
        return -ECONNREFUSED;
    }
}

static void wifi_addScanResult(const struct wifi_scan_result *result)
{
    /* Skip hidden networks and security types that need more than a passphrase. */
    if((result->ssid_length == 0U) || (result->ssid_length > WIFI_SSID_MAX_LEN) ||
       ((result->security != WIFI_SECURITY_TYPE_NONE) && (result->security != WIFI_SECURITY_TYPE_PSK)))
    {
        return;
    }

    struct wifi_scan_entry entry = {.needsPassword = (result->security != WIFI_SECURITY_TYPE_NONE)};
    (void)memcpy(entry.name, result->ssid, result->ssid_length);

    k_spinlock_key_t key = k_spin_lock(&wifi_ScanLock);
    if(!wifi_ScanResultsAreAccepted)
    {
        k_spin_unlock(&wifi_ScanLock, key);
        return;
    }

    size_t weakestIndex = 0U;
    for(size_t index = 0U; index < wifi_ScanCount; index++)
    {
        if(strcmp(wifi_ScanList[index].name, entry.name) == 0)
        {
            if(result->rssi > wifi_ScanSignalStrength[index])
            {
                wifi_ScanList[index] = entry;
                wifi_ScanSignalStrength[index] = result->rssi;
            }
            k_spin_unlock(&wifi_ScanLock, key);
            return;
        }
        if(wifi_ScanSignalStrength[index] < wifi_ScanSignalStrength[weakestIndex])
        {
            weakestIndex = index;
        }
    }

    const size_t destination = (wifi_ScanCount < WIFI_SCAN_LIST_SIZE) ? wifi_ScanCount : weakestIndex;
    if((wifi_ScanCount < WIFI_SCAN_LIST_SIZE) || (result->rssi > wifi_ScanSignalStrength[destination]))
    {
        wifi_ScanList[destination] = entry;
        wifi_ScanSignalStrength[destination] = result->rssi;
        if(wifi_ScanCount < WIFI_SCAN_LIST_SIZE)
        {
            wifi_ScanCount++;
        }
    }
    k_spin_unlock(&wifi_ScanLock, key);
}

static void wifi_handleEvent(struct net_mgmt_event_callback *callback, uint64_t event, struct net_if *iface)
{
    if(iface != wifi_StationInterface)
    {
        return;
    }

    switch(event)
    {
    case NET_EVENT_WIFI_CONNECT_RESULT:
    {
        const struct wifi_status *status = callback->info;
        if(status->status == 0)
        {
            if((atomic_get(&wifi_ConnectionIsRequested) != 0) &&
               (net_if_ipv4_get_global_addr(wifi_StationInterface, NET_ADDR_PREFERRED) != NULL))
            {
                (void)k_event_post(&wifi_Events, WIFI_EVENT_CONNECTED);
            }
        }
        else if(atomic_get(&wifi_DisconnectIsPending) != 0)
        {
            /* ESP32 reports cancellation before association as a failed connect. */
            atomic_set(&wifi_StationIsActive, 0);
            (void)k_event_post(&wifi_Events, WIFI_EVENT_DISCONNECTED);
        }
        else if(atomic_get(&wifi_ConnectionIsRequested) != 0)
        {
            LOG_WRN("Connect rejected (%d)", status->status);
            atomic_set(&wifi_StationIsActive, 0);
            atomic_set(&wifi_ConnectionIsRequested, 0);
            atomic_set(&wifi_FailureCause, wifi_mapFailure(status->status));
            (void)k_event_post(&wifi_Events, WIFI_EVENT_FAILED);
        }
        break;
    }

    case NET_EVENT_WIFI_DISCONNECT_RESULT:
    {
        const bool joinHasFailed = (atomic_get(&wifi_ConnectionIsRequested) != 0) &&
                                   (atomic_get(&wifi_DisconnectIsPending) == 0) &&
                                   (k_event_test(&wifi_Events, WIFI_EVENT_CONNECTED) == 0U);
        atomic_set(&wifi_StationIsActive, 0);
        atomic_set(&wifi_ConnectionIsRequested, 0);
        (void)k_event_post(&wifi_Events, WIFI_EVENT_DISCONNECTED);
        (void)k_event_clear(&wifi_Events, WIFI_EVENT_CONNECTED);
        if(joinHasFailed)
        {
            atomic_set(&wifi_FailureCause, -ENOTCONN);
            (void)k_event_post(&wifi_Events, WIFI_EVENT_FAILED);
        }
        break;
    }

    case NET_EVENT_IPV4_ADDR_DEL:
        (void)k_event_clear(&wifi_Events, WIFI_EVENT_CONNECTED);
        break;

    case NET_EVENT_WIFI_SCAN_RESULT:
        wifi_addScanResult(callback->info);
        break;

    case NET_EVENT_WIFI_SCAN_DONE:
    {
        k_spinlock_key_t key = k_spin_lock(&wifi_ScanLock);
        wifi_ScanIsRunning = false;
        (void)k_event_post(&wifi_Events, WIFI_EVENT_SCAN_DONE);
        k_spin_unlock(&wifi_ScanLock, key);
        break;
    }

    case NET_EVENT_IPV4_ADDR_ADD:
        if(atomic_get(&wifi_ConnectionIsRequested) != 0)
        {
            (void)k_event_post(&wifi_Events, WIFI_EVENT_CONNECTED);
        }
        break;

    default:
        break;
    }
}

static void wifi_rollbackHotspot(void)
{
    int result = wifi_stopDHCPServer();
    if(result != 0)
    {
        LOG_ERR("Hotspot DHCP rollback failed (%d)", result);
    }
    result = wifi_stopHotspot();
    if(result != 0)
    {
        LOG_ERR("Hotspot rollback failed (%d)", result);
    }
}

static int wifi_runServiceStop(struct wifi_service_stop *serviceStop)
{
    int result = 0;
    /* A stop that outlived an earlier caller's bound is waited for rather than queued again. */
    if(k_work_busy_get(&serviceStop->work) == 0)
    {
        (void)k_event_clear(&wifi_Events, serviceStop->completedEvent);
        result = k_work_submit_to_queue(&wifi_ServiceStopQueue, &serviceStop->work);
        if(result < 0)
        {
            return result;
        }
    }

    if(k_event_wait(&wifi_Events, serviceStop->completedEvent, false, K_MSEC(WIFI_SERVICE_STOP_TIMEOUT_MS)) == 0U)
    {
        LOG_ERR("Driver stop did not return within %d ms", WIFI_SERVICE_STOP_TIMEOUT_MS);
        return -ETIMEDOUT;
    }
    return serviceStop->result;
}

static void wifi_stopDHCPServerInDriver(struct k_work *work)
{
    ARG_UNUSED(work);
    int result = net_dhcpv4_server_stop(wifi_HotspotInterface);
    wifi_DHCPServerStop.result = (result == -ENOENT) ? 0 : result;
    (void)k_event_post(&wifi_Events, wifi_DHCPServerStop.completedEvent);
}

static void wifi_stopHotspotInDriver(struct k_work *work)
{
    ARG_UNUSED(work);
    int result = net_mgmt(NET_REQUEST_WIFI_AP_DISABLE, wifi_HotspotInterface, NULL, 0);
    wifi_HotspotStop.result = (result == -EALREADY) ? 0 : result;
    (void)k_event_post(&wifi_Events, wifi_HotspotStop.completedEvent);
}

static bool wifi_isTimeSynchronizationCurrent(uint32_t generation)
{
    return (generation == wifi_TimeSynchronizationGeneration) && (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_PENDING);
}

static bool wifi_isTimeSynchronizationAdmitted(uint32_t generation)
{
    (void)k_mutex_lock(&wifi_TimeSynchronizationLock, K_FOREVER);
    const bool isAdmitted = wifi_isTimeSynchronizationCurrent(generation);
    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);
    return isAdmitted;
}

static int wifi_receiveTimeResponse(struct sntp_time *nativeTime)
{
    const int socket = wifi_TimeSynchronizationContext.sock.fd;
    struct zsock_pollfd descriptor = {.fd = socket, .events = ZSOCK_POLLIN};

    const int ready = zsock_poll(&descriptor, 1, WIFI_TIME_SYNCHRONIZATION_POLL_INTERVAL_MS);
    if(ready < 0)
    {
        return -errno;
    }
    if(ready == 0)
    {
        return -ETIMEDOUT;
    }

    /* Inspect leap indicator and stratum before parsing; Zephyr's SNTP parser only rejects stratum 0. */
    uint8_t header[WIFI_SNTP_HEADER_SIZE] = {0};
    const ssize_t received = zsock_recv(socket, header, sizeof(header), ZSOCK_MSG_PEEK);
    if(received < 0)
    {
        return -errno;
    }
    if(received == (ssize_t)sizeof(header))
    {
        const uint8_t leapIndicator = (header[0] >> WIFI_SNTP_LEAP_INDICATOR_SHIFT);
        const uint8_t stratum = header[1];
        if((leapIndicator == WIFI_SNTP_LEAP_INDICATOR_ALARM) || (stratum < WIFI_SNTP_STRATUM_MINIMUM) || (stratum > WIFI_SNTP_STRATUM_MAXIMUM))
        {
            return -EPROTO;
        }
    }
    return sntp_recv_response(&wifi_TimeSynchronizationContext, 0, nativeTime);
}

static int wifi_exchangeTimeSample(uint32_t generation, k_timepoint_t deadline, const struct net_sockaddr_in *address, struct normalised_time *sample)
{
    if(!wifi_isTimeSynchronizationAdmitted(generation))
    {
        return -ECANCELED;
    }

    struct net_sockaddr_in serverAddress = *address;
    serverAddress.sin_port = net_htons(WIFI_SNTP_PORT);

    int result = sntp_init(&wifi_TimeSynchronizationContext, (const struct net_sockaddr *)&serverAddress, sizeof(serverAddress));
    if(result != 0)
    {
        return result;
    }
    wifi_TimeSynchronizationSocketIsOpen = true;

    const struct zsock_timeval sendTimeout = {
        .tv_sec = 0,
        .tv_usec = (long)((uint64_t)WIFI_TIME_SYNCHRONIZATION_POLL_INTERVAL_MS * USEC_PER_MSEC),
    };
    if(zsock_setsockopt(wifi_TimeSynchronizationContext.sock.fd, ZSOCK_SOL_SOCKET, ZSOCK_SO_SNDTIMEO, &sendTimeout, sizeof(sendTimeout)) != 0)
    {
        return -errno;
    }

    struct sntp_time nativeTime = {0};
    /* Zero receive timeout leaves reception to wifi_receiveTimeResponse(), which checks server state first. */
    result = sntp_query(&wifi_TimeSynchronizationContext, 0, &nativeTime);
    if(result == 0)
    {
        return -EPROTO;
    }

    while((result == -ETIMEDOUT) && !sys_timepoint_expired(deadline) && wifi_isTimeSynchronizationAdmitted(generation))
    {
        result = wifi_receiveTimeResponse(&nativeTime);
    }

    if(result != 0)
    {
        return result;
    }
    if(nativeTime.fraction >= USEC_PER_SEC)
    {
        return -EINVAL;
    }

    *sample = (struct normalised_time){
        .utc_seconds = nativeTime.seconds,
        .utc_fraction_nanoseconds = nativeTime.fraction * NSEC_PER_USEC,
        .receive_monotonic_microseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks()),
        .estimated_uncertainty_microseconds = nativeTime.uncertainty_us,
    };
    return 0;
}

static void wifi_publishTimeSynchronizationResult(uint32_t generation, int result, const struct normalised_time *sample)
{
    (void)k_mutex_lock(&wifi_TimeSynchronizationLock, K_FOREVER);

    const bool isUnfinished = (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_PENDING) ||
                              (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_CANCELLING);
    if((generation == wifi_TimeSynchronizationGeneration) && isUnfinished)
    {
        if(wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_CANCELLING)
        {
            result = -ECANCELED;
        }
        wifi_TimeSynchronizationResult = result;
        if(result == 0)
        {
            wifi_TimeSynchronizationSample = *sample;
        }
        wifi_TimeServerHostname = NULL;
        wifi_TimeSynchronizationState = WIFI_TIME_SYNCHRONIZATION_COMPLETED;
        (void)k_event_post(&wifi_Events, WIFI_EVENT_TIME_SYNCHRONIZED);
    }

    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);
}

static void wifi_runTimeSynchronization(struct k_work *work)
{
    ARG_UNUSED(work);

    (void)k_mutex_lock(&wifi_TimeSynchronizationLock, K_FOREVER);
    const uint32_t generation = wifi_TimeSynchronizationGeneration;
    const char *hostname = wifi_TimeServerHostname;
    const bool isClaimed = (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_PENDING) && !wifi_TimeSynchronizationIsClaimed;
    if(isClaimed)
    {
        wifi_TimeSynchronizationIsClaimed = true;
    }
    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);

    if(!isClaimed)
    {
        return;
    }

    const k_timepoint_t deadline = sys_timepoint_calc(K_MSEC(WIFI_TIME_SYNCHRONIZATION_OPERATION_TIMEOUT_MS));
    struct net_sockaddr_in address = {0};
    struct normalised_time sample = {0};

    int result = wifi_resolveIpv4(&wifi_TimeServerLookup,
                                  hostname,
                                  generation,
                                  deadline,
                                  WIFI_TIME_SYNCHRONIZATION_OPERATION_TIMEOUT_MS,
                                  WIFI_TIME_SYNCHRONIZATION_POLL_INTERVAL_MS,
                                  &address);
    if(result == 0)
    {
        result = wifi_exchangeTimeSample(generation, deadline, &address, &sample);
    }

    if(wifi_TimeSynchronizationSocketIsOpen)
    {
        sntp_close(&wifi_TimeSynchronizationContext);
        wifi_TimeSynchronizationSocketIsOpen = false;
    }

    const int releaseResult = wifi_releaseLookup(&wifi_TimeServerLookup);
    if(releaseResult != 0)
    {
        LOG_ERR("Time synchronization release failed (%d)", releaseResult);
        return;
    }
    wifi_publishTimeSynchronizationResult(generation, result, (result == 0) ? &sample : NULL);
}

int wifi_init(void)
{
    wifi_StationInterface = net_if_get_wifi_sta();
    wifi_HotspotInterface = net_if_get_wifi_sap();

    if(wifi_StationInterface == NULL)
    {
        LOG_ERR("No Wi-Fi station interface");
        return -ENODEV;
    }

    net_mgmt_init_event_callback(&wifi_LinkLayerCallback, wifi_handleEvent, WIFI_LINK_LAYER_EVENTS);
    net_mgmt_add_event_callback(&wifi_LinkLayerCallback);
    net_mgmt_init_event_callback(&wifi_NetworkLayerCallback, wifi_handleEvent, WIFI_NETWORK_LAYER_EVENTS);
    net_mgmt_add_event_callback(&wifi_NetworkLayerCallback);

    const struct k_work_queue_config timeQueueConfig = {.name = "wifi_time_synchronization"};
    k_work_init(&wifi_TimeSynchronizationWork, wifi_runTimeSynchronization);
    k_work_queue_start(&wifi_TimeSynchronizationQueue,
                       wifi_TimeSynchronizationStack,
                       K_THREAD_STACK_SIZEOF(wifi_TimeSynchronizationStack),
                       WIFI_TIME_SYNCHRONIZATION_PRIORITY,
                       &timeQueueConfig);

    const struct k_work_queue_config stopQueueConfig = {.name = "wifi_service_stop"};
    k_work_init(&wifi_DHCPServerStop.work, wifi_stopDHCPServerInDriver);
    k_work_init(&wifi_HotspotStop.work, wifi_stopHotspotInDriver);
    k_work_queue_start(&wifi_ServiceStopQueue,
                       wifi_ServiceStopStack,
                       K_THREAD_STACK_SIZEOF(wifi_ServiceStopStack),
                       WIFI_SERVICE_STOP_PRIORITY,
                       &stopQueueConfig);

    return 0;
}

bool wifi_isValidNetwork(const struct wifi_network *network)
{
    if(network == NULL)
    {
        return false;
    }

    const size_t nameLength = strnlen(network->name, sizeof(network->name));
    const size_t passwordLength = strnlen(network->password, sizeof(network->password));
    if((nameLength == 0U) || (nameLength >= sizeof(network->name)))
    {
        return false;
    }
    if((passwordLength != 0U) && ((passwordLength < WIFI_PSK_MIN_LEN) || (passwordLength >= sizeof(network->password))))
    {
        return false;
    }
    if(passwordLength == WIFI_PSK_MAX_LEN)
    {
        for(size_t index = 0U; index < passwordLength; index++)
        {
            if(isxdigit((unsigned char)network->password[index]) == 0)
            {
                return false;
            }
        }
    }
    return true;
}

int wifi_connect(const struct wifi_network *network)
{
    if(!wifi_isValidNetwork(network))
    {
        return -EINVAL;
    }

    /* Driver events carry no request identity; drain any old disconnect before rearming. */
    int result = wifi_disconnect();
    if(result != 0)
    {
        return result;
    }

    const size_t passwordLength = strlen(network->password);
    struct wifi_connect_req_params parameters = {
        .ssid = (const uint8_t *)network->name,
        .ssid_length = (uint8_t)strlen(network->name),
        .psk = (const uint8_t *)network->password,
        .psk_length = (uint8_t)passwordLength,
        .security = (passwordLength != 0U) ? WIFI_SECURITY_TYPE_PSK : WIFI_SECURITY_TYPE_NONE,
        .band = WIFI_FREQ_BAND_2_4_GHZ,
        .channel = WIFI_CHANNEL_ANY,
        .mfp = WIFI_MFP_OPTIONAL,
        .timeout = SYS_FOREVER_MS,
    };

    (void)k_event_clear(&wifi_Events, WIFI_EVENT_CONNECTED | WIFI_EVENT_FAILED);
    atomic_set(&wifi_ConnectionIsRequested, 1);
    atomic_set(&wifi_StationIsActive, 1);

    result = net_mgmt(NET_REQUEST_WIFI_CONNECT, wifi_StationInterface, &parameters, sizeof(parameters));
    if(result != 0)
    {
        atomic_set(&wifi_ConnectionIsRequested, 0);
        atomic_set(&wifi_StationIsActive, 0);
        LOG_ERR("Connect request failed (%d)", result);
    }
    return result;
}

int wifi_waitForConnection(k_timeout_t timeout)
{
    const uint32_t events = k_event_wait(&wifi_Events, WIFI_EVENT_CONNECTED | WIFI_EVENT_FAILED, false, timeout);
    if((events & WIFI_EVENT_CONNECTED) != 0U)
    {
        return 0;
    }
    if((events & WIFI_EVENT_FAILED) != 0U)
    {
        return (int)atomic_get(&wifi_FailureCause);
    }
    return -EAGAIN;
}

int wifi_disconnect(void)
{
    atomic_set(&wifi_ConnectionIsRequested, 0);
    (void)k_event_clear(&wifi_Events, WIFI_EVENT_CONNECTED | WIFI_EVENT_FAILED);

    int result = 0;
    if(atomic_get(&wifi_StationIsActive) != 0)
    {
        (void)k_event_clear(&wifi_Events, WIFI_EVENT_DISCONNECTED);
        atomic_set(&wifi_DisconnectIsPending, 1);
        result = net_mgmt(NET_REQUEST_WIFI_DISCONNECT, wifi_StationInterface, NULL, 0);
        if(result == 0)
        {
            if(k_event_wait(&wifi_Events, WIFI_EVENT_DISCONNECTED, false, K_MSEC(1000)) == 0U)
            {
                result = -ETIMEDOUT;
            }
        }
        else if(result == -EALREADY)
        {
            atomic_set(&wifi_StationIsActive, 0);
            result = 0;
        }
    }
    atomic_set(&wifi_DisconnectIsPending, 0);

    if(result != 0)
    {
        return result;
    }

    /* Zephyr's DHCPv4 client can keep its address when stopped while rebinding. */
    const struct net_in_addr *address = net_if_ipv4_get_global_addr(wifi_StationInterface, NET_ADDR_PREFERRED);
    while(address != NULL)
    {
        struct net_in_addr previousAddress = *address;
        if(!net_if_ipv4_addr_rm(wifi_StationInterface, &previousAddress))
        {
            return -EIO;
        }
        address = net_if_ipv4_get_global_addr(wifi_StationInterface, NET_ADDR_PREFERRED);
    }
    return 0;
}

bool wifi_isConnected(void)
{
    return k_event_test(&wifi_Events, WIFI_EVENT_CONNECTED) != 0U;
}

int wifi_getAddress(char *text, size_t size)
{
    if((text == NULL) || (size == 0U))
    {
        return -EINVAL;
    }

    text[0] = '\0';
    if(!wifi_isConnected())
    {
        return -ENOTCONN;
    }

    const struct net_in_addr *address = net_if_ipv4_get_global_addr(wifi_StationInterface, NET_ADDR_PREFERRED);
    if(address == NULL)
    {
        return -ENOTCONN;
    }
    if(net_addr_ntop(NET_AF_INET, address, text, size) == NULL)
    {
        text[0] = '\0';
        return -ENOSPC;
    }
    return 0;
}

int wifi_getDeviceIdentifier(char *identifier, size_t size)
{
    if((identifier != NULL) && (size > 0U))
    {
        identifier[0] = '\0';
    }
    if((identifier == NULL) || (size < WIFI_DEVICE_IDENTIFIER_SIZE))
    {
        return -EINVAL;
    }

    uint8_t mac[WIFI_MAC_SIZE] = {0};
    if(esp_efuse_mac_get_default(mac) != ESP_OK)
    {
        return -EIO;
    }
    if(((mac[0] & WIFI_MAC_MULTICAST_BIT) != 0U) || ((mac[0] | mac[1] | mac[2] | mac[3] | mac[4] | mac[5]) == 0U))
    {
        return -ENODATA;
    }

    (void)snprintk(identifier, size, WIFI_DEVICE_IDENTIFIER_PREFIX "%02X%02X%02X%02X%02X%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    return 0;
}

int wifi_startScan(void)
{
    k_spinlock_key_t key = k_spin_lock(&wifi_ScanLock);
    if(wifi_ScanIsRunning)
    {
        k_spin_unlock(&wifi_ScanLock, key);
        return -EBUSY;
    }
    (void)k_event_clear(&wifi_Events, WIFI_EVENT_SCAN_DONE);
    wifi_ScanCount = 0U;
    wifi_ScanIsRunning = true;
    wifi_ScanResultsAreAccepted = true;
    k_spin_unlock(&wifi_ScanLock, key);

    const int result = net_mgmt(NET_REQUEST_WIFI_SCAN, wifi_StationInterface, NULL, 0);
    if(result != 0)
    {
        key = k_spin_lock(&wifi_ScanLock);
        wifi_ScanIsRunning = false;
        wifi_ScanResultsAreAccepted = false;
        k_spin_unlock(&wifi_ScanLock, key);
        LOG_ERR("Scan request failed (%d)", result);
    }
    return result;
}

int wifi_cancelScan(void)
{
    k_spinlock_key_t key = k_spin_lock(&wifi_ScanLock);
    const bool isRunning = wifi_ScanIsRunning;
    wifi_ScanResultsAreAccepted = false;
    k_spin_unlock(&wifi_ScanLock, key);

    if(isRunning && (k_event_wait(&wifi_Events, WIFI_EVENT_SCAN_DONE, false, K_MSEC(WIFI_SCAN_CANCEL_TIMEOUT_MS)) == 0U))
    {
        LOG_ERR("Scan did not stop within %d ms", WIFI_SCAN_CANCEL_TIMEOUT_MS);
        return -ETIMEDOUT;
    }
    return 0;
}

int wifi_waitForScanResult(struct wifi_scan_entry *list, size_t listSize, k_timeout_t timeout)
{
    if(k_event_wait(&wifi_Events, WIFI_EVENT_SCAN_DONE, false, timeout) == 0U)
    {
        return -EAGAIN;
    }

    k_spinlock_key_t key = k_spin_lock(&wifi_ScanLock);
    const size_t count = MIN(wifi_ScanCount, listSize);
    const bool isAccepted = wifi_ScanResultsAreAccepted;
    (void)memcpy(list, wifi_ScanList, count * sizeof(list[0]));
    k_spin_unlock(&wifi_ScanLock, key);

    if(!isAccepted)
    {
        return -ECANCELED;
    }
    LOG_DBG("Scan found %u networks", (unsigned int)count);
    return (int)count;
}

int wifi_startHotspot(void)
{
    char identifier[WIFI_DEVICE_IDENTIFIER_SIZE] = "";
    int result = wifi_getDeviceIdentifier(identifier, sizeof(identifier));
    if(result != 0)
    {
        return result;
    }
    if(wifi_HotspotInterface == NULL)
    {
        return -ENODEV;
    }

    struct net_in_addr address;
    struct net_in_addr netmask;
    if((net_addr_pton(NET_AF_INET, WIFI_HOTSPOT_ADDRESS, &address) != 0) ||
       (net_addr_pton(NET_AF_INET, WIFI_HOTSPOT_NETMASK, &netmask) != 0))
    {
        return -EINVAL;
    }

    if(net_if_ipv4_addr_lookup(&address, NULL) == NULL)
    {
        if(net_if_ipv4_addr_add(wifi_HotspotInterface, &address, NET_ADDR_MANUAL, 0) == NULL)
        {
            return -ENOMEM;
        }
        (void)net_if_ipv4_set_netmask_by_addr(wifi_HotspotInterface, &address, &netmask);
        net_if_ipv4_set_gw(wifi_HotspotInterface, &address);
    }

    char name[WIFI_HOTSPOT_NAME_SIZE];
    (void)snprintk(name, sizeof(name), "Stetho-%.*s", (int)(2U * WIFI_MAC_SIZE), &identifier[sizeof(WIFI_DEVICE_IDENTIFIER_PREFIX) - 1U]);

    struct wifi_connect_req_params parameters = {
        .ssid = (const uint8_t *)name,
        .ssid_length = (uint8_t)strlen(name),
        .security = WIFI_SECURITY_TYPE_NONE,
        .band = WIFI_FREQ_BAND_2_4_GHZ,
        .channel = WIFI_CHANNEL_ANY,
    };

    result = net_mgmt(NET_REQUEST_WIFI_AP_ENABLE, wifi_HotspotInterface, &parameters, sizeof(parameters));
    if(result == 0)
    {
        /* Zephyr's ESP32 driver hardcodes five clients and lacks AP_CONFIG_PARAM. */
        wifi_config_t hotspotConfiguration;
        if(esp_wifi_get_config(WIFI_IF_AP, &hotspotConfiguration) != ESP_OK)
        {
            result = -EIO;
        }
        else
        {
            hotspotConfiguration.ap.max_connection = 1;
            if(esp_wifi_set_config(WIFI_IF_AP, &hotspotConfiguration) != ESP_OK)
            {
                result = -EIO;
            }
        }
        (void)memset(&hotspotConfiguration, 0, sizeof(hotspotConfiguration));
    }

    if(result != 0)
    {
        wifi_rollbackHotspot();
        return result;
    }
    LOG_DBG("Hotspot \"%s\" open at %s", name, WIFI_HOTSPOT_ADDRESS);
    return 0;
}

int wifi_stopHotspot(void)
{
    return (wifi_HotspotInterface != NULL) ? wifi_runServiceStop(&wifi_HotspotStop) : 0;
}

int wifi_startDHCPServer(void)
{
    struct net_in_addr poolStart;
    if((wifi_HotspotInterface == NULL) || (net_addr_pton(NET_AF_INET, WIFI_HOTSPOT_ADDRESS, &poolStart) != 0))
    {
        return -ENODEV;
    }

    poolStart.s4_addr[3] = WIFI_HOTSPOT_POOL_START;
    const int result = net_dhcpv4_server_start(wifi_HotspotInterface, &poolStart);
    if((result == 0) || (result == -EALREADY))
    {
        return 0;
    }
    wifi_rollbackHotspot();
    return result;
}

int wifi_stopDHCPServer(void)
{
    return (wifi_HotspotInterface != NULL) ? wifi_runServiceStop(&wifi_DHCPServerStop) : 0;
}

int wifi_startTimeSynchronization(const char *ntpServer)
{
    if((ntpServer == NULL) || (ntpServer[0] == '\0'))
    {
        return -EINVAL;
    }

    int result = 0;
    (void)k_mutex_lock(&wifi_TimeSynchronizationLock, K_FOREVER);

    if((wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_PENDING) ||
       (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_CANCELLING))
    {
        result = -EBUSY;
    }
    else
    {
        const int submissionResult = k_work_submit_to_queue(&wifi_TimeSynchronizationQueue, &wifi_TimeSynchronizationWork);
        if(submissionResult < 0)
        {
            result = submissionResult;
        }
        else
        {
            wifi_TimeSynchronizationGeneration++;
            wifi_TimeServerHostname = ntpServer;
            wifi_TimeSynchronizationIsClaimed = false;
            wifi_TimeSynchronizationState = WIFI_TIME_SYNCHRONIZATION_PENDING;
            (void)k_event_clear(&wifi_Events, WIFI_EVENT_TIME_SYNCHRONIZED);
        }
    }

    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);
    return result;
}

int wifi_waitForTimeSynchronization(struct normalised_time *time, k_timeout_t timeout)
{
    if(time == NULL)
    {
        return -EINVAL;
    }

    const k_timepoint_t deadline = sys_timepoint_calc(timeout);
    if(k_mutex_lock(&wifi_TimeSynchronizationLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -EAGAIN;
    }
    const enum wifi_time_synchronization_state stateBeforeWait = wifi_TimeSynchronizationState;
    const uint32_t awaitedGeneration = wifi_TimeSynchronizationGeneration;
    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);

    if(stateBeforeWait == WIFI_TIME_SYNCHRONIZATION_IDLE)
    {
        return -EINVAL;
    }
    if(stateBeforeWait != WIFI_TIME_SYNCHRONIZATION_COMPLETED)
    {
        (void)k_event_wait(&wifi_Events, WIFI_EVENT_TIME_SYNCHRONIZED, false, sys_timepoint_timeout(deadline));
    }

    if(k_mutex_lock(&wifi_TimeSynchronizationLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -EAGAIN;
    }

    int result = -EAGAIN;
    if(wifi_TimeSynchronizationGeneration != awaitedGeneration)
    {
        result = -ECANCELED;
    }
    else if(wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_COMPLETED)
    {
        result = wifi_TimeSynchronizationResult;
        if(result == 0)
        {
            *time = wifi_TimeSynchronizationSample;
        }
    }
    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);
    return result;
}

int wifi_cancelTimeSynchronization(void)
{
    const k_timepoint_t deadline = sys_timepoint_calc(K_MSEC(WIFI_TIME_SYNCHRONIZATION_CANCEL_TIMEOUT_MS));
    if(k_mutex_lock(&wifi_TimeSynchronizationLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -ETIMEDOUT;
    }

    const uint32_t generation = wifi_TimeSynchronizationGeneration;
    bool isWithdrawnBeforeWorker = false;
    if(wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_PENDING)
    {
        wifi_TimeSynchronizationState = WIFI_TIME_SYNCHRONIZATION_CANCELLING;
        isWithdrawnBeforeWorker = !wifi_TimeSynchronizationIsClaimed;
    }
    const bool isWorkerReleasing = (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_CANCELLING) && !isWithdrawnBeforeWorker;
    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);

    if(isWithdrawnBeforeWorker)
    {
        wifi_publishTimeSynchronizationResult(generation, -ECANCELED, NULL);
    }
    else if(isWorkerReleasing)
    {
        (void)k_event_wait(&wifi_Events, WIFI_EVENT_TIME_SYNCHRONIZED, false, sys_timepoint_timeout(deadline));
    }

    if(k_mutex_lock(&wifi_TimeSynchronizationLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -ETIMEDOUT;
    }
    const int result = (wifi_TimeSynchronizationState == WIFI_TIME_SYNCHRONIZATION_CANCELLING) ? -ETIMEDOUT : 0;
    (void)k_mutex_unlock(&wifi_TimeSynchronizationLock);
    return result;
}

int wifi_applyTimeSynchronization(const struct normalised_time *time, struct applied_time_anchor *anchor)
{
    if((time == NULL) || (anchor == NULL) || (time->utc_fraction_nanoseconds >= NSEC_PER_SEC))
    {
        return -EINVAL;
    }

    const uint64_t maximumUTCSeconds = (uint64_t)SYS_TIME_T_MAX;
    if(time->utc_seconds > maximumUTCSeconds)
    {
        return -ERANGE;
    }

    const uint64_t appliedMonotonicMicroseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
    if(time->receive_monotonic_microseconds > appliedMonotonicMicroseconds)
    {
        return -EINVAL;
    }

    const uint64_t elapsedMicroseconds = appliedMonotonicMicroseconds - time->receive_monotonic_microseconds;
    uint64_t elapsedSeconds = elapsedMicroseconds / USEC_PER_SEC;
    uint32_t advancedFractionNanoseconds = time->utc_fraction_nanoseconds + (uint32_t)((elapsedMicroseconds % USEC_PER_SEC) * NSEC_PER_USEC);
    if(advancedFractionNanoseconds >= NSEC_PER_SEC)
    {
        advancedFractionNanoseconds -= NSEC_PER_SEC;
        elapsedSeconds++;
    }
    if(elapsedSeconds > (maximumUTCSeconds - time->utc_seconds))
    {
        return -ERANGE;
    }

    const struct applied_time_anchor appliedAnchor = {
        .utc_seconds = time->utc_seconds + elapsedSeconds,
        .utc_fraction_nanoseconds = advancedFractionNanoseconds,
        .applied_monotonic_microseconds = appliedMonotonicMicroseconds,
        .estimated_uncertainty_microseconds = time->estimated_uncertainty_microseconds,
    };
    const struct timespec realTime = {
        .tv_sec = (time_t)appliedAnchor.utc_seconds,
        .tv_nsec = (long)appliedAnchor.utc_fraction_nanoseconds,
    };

    const int result = sys_clock_settime(SYS_CLOCK_REALTIME, &realTime);
    if(result == 0)
    {
        *anchor = appliedAnchor;
    }
    return result;
}

/** @} */
