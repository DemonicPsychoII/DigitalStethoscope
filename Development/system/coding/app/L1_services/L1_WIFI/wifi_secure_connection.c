/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_WIFI
 * @{
 * @file
 * Secure TLS 1.3 connection and HTTP/1.1 exchange to the configured server.
 */

#include "wifi.h"
#include "wifi_dns.h"
#include "wifi_http.h"

#include <errno.h>
#include <string.h>
#include <strings.h>
#include <time.h>

#include <esp_attr.h>
#include <mbedtls/ssl.h>
#include <mbedtls/x509_crt.h>
#include <psa/crypto.h>

#include <zephyr/logging/log.h>
#include <zephyr/net/net_ip.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/timeutil.h>

#define WIFI_SECURE_EVENT_COMPLETED      BIT(0)
#define WIFI_SECURE_EVENT_RESOLVED       BIT(1)
#define WIFI_SECURE_STACK_SIZE           (8192)
#define WIFI_SECURE_PRIORITY             (10)
#define WIFI_SECURE_POLL_INTERVAL_MS     (100)
#define WIFI_SECURE_CANCEL_TIMEOUT_MS    (1000)
#define WIFI_SECURE_HOST_MAX_LENGTH      (253)
#define WIFI_SECURE_DEFAULT_PORT         (443)
#define WIFI_SECURE_BASE_PATH_MAX_LENGTH (256)
#define WIFI_SECURE_RECEIVE_CHUNK_SIZE   (512)

enum wifi_secure_state
{
    WIFI_SECURE_IDLE,
    WIFI_SECURE_PENDING,
    WIFI_SECURE_CANCELLING,
    WIFI_SECURE_COMPLETED,
};

enum wifi_secure_operation
{
    WIFI_SECURE_OPERATION_CONNECT,
    WIFI_SECURE_OPERATION_EXCHANGE,
};

LOG_MODULE_REGISTER(wifi_secure, LOG_LEVEL_INF);

static bool wifi_isSecureConnectionCurrent(uint32_t generation);

K_EVENT_DEFINE(wifi_SecureEvents);
K_MUTEX_DEFINE(wifi_SecureLock);

static enum wifi_secure_state wifi_SecureState;
static uint32_t wifi_SecureGeneration;
static bool wifi_SecureIsClaimed;
static k_timepoint_t wifi_SecureDeadline;
static int wifi_SecureResult;
static enum wifi_secure_connection_cause wifi_SecureCause;
static bool wifi_SecureConnectionIsRetained;
static enum wifi_secure_operation wifi_SecureOperation;
static const struct wifi_http_request *wifi_SecureRequest;
static struct wifi_http_response *wifi_SecureResponse;
static char wifi_SecureRequestHead[WIFI_HTTP_REQUEST_HEAD_CAPACITY];
static size_t wifi_SecureRequestHeadLength;

static struct wifi_dns_lookup wifi_SecureServerLookup = {
    .lock = &wifi_SecureLock,
    .events = &wifi_SecureEvents,
    .resolvedEvent = WIFI_SECURE_EVENT_RESOLVED,
    .isCurrent = wifi_isSecureConnectionCurrent,
};

/* Configured once at boot, read-only afterwards. */
static bool wifi_SecureServerIsConfigured;
static char wifi_SecureHost[WIFI_SECURE_HOST_MAX_LENGTH + 1];
static uint16_t wifi_SecurePort;
static char wifi_SecureBasePath[WIFI_SECURE_BASE_PATH_MAX_LENGTH + 1];
static bool wifi_SecureHostIsAddress;
static struct net_sockaddr_in wifi_SecureHostAddress;
static struct wifi_secure_server wifi_SecureServer;
static mbedtls_x509_crt wifi_TrustedCertificate EXT_RAM_BSS_ATTR;
static mbedtls_ssl_config wifi_SecureConfiguration EXT_RAM_BSS_ATTR;

/* Owned by the worker during an operation, then by the retained connection. */
static int wifi_SecureSocket = -1;
static mbedtls_ssl_context wifi_SecureSession EXT_RAM_BSS_ATTR;
static bool wifi_SecureSessionIsSetUp;

K_THREAD_STACK_DEFINE(wifi_SecureStack, WIFI_SECURE_STACK_SIZE);
static struct k_work_q wifi_SecureQueue;
static struct k_work wifi_SecureWork;

static bool wifi_isSecureConnectionCurrent(uint32_t generation)
{
    return (generation == wifi_SecureGeneration) && (wifi_SecureState == WIFI_SECURE_PENDING);
}

static bool wifi_isSecureConnectionAdmitted(uint32_t generation)
{
    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
    const bool isAdmitted = wifi_isSecureConnectionCurrent(generation);
    (void)k_mutex_unlock(&wifi_SecureLock);
    return isAdmitted;
}

static int wifi_releaseSecureResources(void)
{
    if(wifi_SecureSessionIsSetUp)
    {
        mbedtls_ssl_free(&wifi_SecureSession);
        wifi_SecureSessionIsSetUp = false;
    }
    if(wifi_SecureSocket >= 0)
    {
        (void)zsock_close(wifi_SecureSocket);
        wifi_SecureSocket = -1;
    }
    return wifi_releaseLookup(&wifi_SecureServerLookup);
}

static void wifi_publishSecureResult(uint32_t generation, int result, enum wifi_secure_connection_cause cause)
{
    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);

    const bool isUnfinished = (wifi_SecureState == WIFI_SECURE_PENDING) || (wifi_SecureState == WIFI_SECURE_CANCELLING);
    if((generation == wifi_SecureGeneration) && isUnfinished)
    {
        if((wifi_SecureState == WIFI_SECURE_CANCELLING) && (result != 0))
        {
            result = -ECANCELED;
            cause = WIFI_SECURE_CONNECTION_CAUSE_CANCELLED;
        }
        wifi_SecureResult = result;
        wifi_SecureCause = cause;
        wifi_SecureState = WIFI_SECURE_COMPLETED;
        (void)k_event_post(&wifi_SecureEvents, WIFI_SECURE_EVENT_COMPLETED);
    }

    (void)k_mutex_unlock(&wifi_SecureLock);
}

static int wifi_sendSecureData(void *context, const unsigned char *data, size_t length)
{
    const ssize_t sent = zsock_send(*(const int *)context, data, length, ZSOCK_MSG_DONTWAIT);
    if(sent >= 0)
    {
        return (int)sent;
    }
    return ((errno == EAGAIN) || (errno == EWOULDBLOCK)) ? MBEDTLS_ERR_SSL_WANT_WRITE : MBEDTLS_ERR_SSL_INTERNAL_ERROR;
}

static int wifi_receiveSecureData(void *context, unsigned char *data, size_t length)
{
    const ssize_t received = zsock_recv(*(const int *)context, data, length, ZSOCK_MSG_DONTWAIT);
    if(received > 0)
    {
        return (int)received;
    }
    if(received == 0)
    {
        return MBEDTLS_ERR_SSL_CONN_EOF;
    }
    return ((errno == EAGAIN) || (errno == EWOULDBLOCK)) ? MBEDTLS_ERR_SSL_WANT_READ : MBEDTLS_ERR_SSL_INTERNAL_ERROR;
}

static int wifi_waitForSocket(uint32_t generation, k_timepoint_t deadline, short events)
{
    while(true)
    {
        if(!wifi_isSecureConnectionAdmitted(generation))
        {
            return -ECANCELED;
        }
        if(sys_timepoint_expired(deadline))
        {
            return -ETIMEDOUT;
        }

        struct zsock_pollfd descriptor = {.fd = wifi_SecureSocket, .events = events};
        const int ready = zsock_poll(&descriptor, 1, WIFI_SECURE_POLL_INTERVAL_MS);
        if(ready < 0)
        {
            return -errno;
        }
        if(ready > 0)
        {
            /* POLLHUP alone still lets mbedTLS read remaining data and report the close. */
            return ((descriptor.revents & (ZSOCK_POLLERR | ZSOCK_POLLNVAL)) != 0) ? -ECONNRESET : 0;
        }
    }
}

static int wifi_resolveSecureServer(uint32_t generation, k_timepoint_t deadline, struct net_sockaddr_in *address)
{
    if(wifi_SecureHostIsAddress)
    {
        *address = wifi_SecureHostAddress;
        return 0;
    }

    const k_timeout_t remaining = sys_timepoint_timeout(deadline);
    if(remaining.ticks <= 0)
    {
        return -ETIMEDOUT;
    }
    return wifi_resolveIpv4(&wifi_SecureServerLookup,
                            wifi_SecureHost,
                            generation,
                            deadline,
                            (int32_t)k_ticks_to_ms_ceil32(remaining.ticks),
                            WIFI_SECURE_POLL_INTERVAL_MS,
                            address);
}

static int wifi_connectSecureSocket(uint32_t generation, k_timepoint_t deadline, const struct net_sockaddr_in *address)
{
    struct net_sockaddr_in serverAddress = *address;
    serverAddress.sin_port = net_htons(wifi_SecurePort);

    wifi_SecureSocket = zsock_socket(NET_AF_INET, NET_SOCK_STREAM, NET_IPPROTO_TCP);
    if(wifi_SecureSocket < 0)
    {
        return -errno;
    }

    const int flags = zsock_fcntl(wifi_SecureSocket, ZVFS_F_GETFL, 0);
    if((flags < 0) || (zsock_fcntl(wifi_SecureSocket, ZVFS_F_SETFL, flags | ZVFS_O_NONBLOCK) < 0))
    {
        return -errno;
    }

    if(zsock_connect(wifi_SecureSocket, (const struct net_sockaddr *)&serverAddress, sizeof(serverAddress)) == 0)
    {
        return 0;
    }
    if(errno != EINPROGRESS)
    {
        return -errno;
    }

    const int waitResult = wifi_waitForSocket(generation, deadline, ZSOCK_POLLOUT);
    if(waitResult != 0)
    {
        return waitResult;
    }

    int socketError = 0;
    net_socklen_t length = sizeof(socketError);
    if(zsock_getsockopt(wifi_SecureSocket, ZSOCK_SOL_SOCKET, ZSOCK_SO_ERROR, &socketError, &length) < 0)
    {
        return -errno;
    }
    return (socketError != 0) ? -socketError : 0;
}

static int wifi_runHandshake(uint32_t generation, k_timepoint_t deadline, enum wifi_secure_connection_cause *cause)
{
    mbedtls_ssl_init(&wifi_SecureSession);
    wifi_SecureSessionIsSetUp = true;

    if((mbedtls_ssl_setup(&wifi_SecureSession, &wifi_SecureConfiguration) != 0) ||
       (mbedtls_ssl_set_hostname(&wifi_SecureSession, wifi_SecureHost) != 0))
    {
        *cause = WIFI_SECURE_CONNECTION_CAUSE_CONFIGURATION;
        return -ENOMEM;
    }
    mbedtls_ssl_set_bio(&wifi_SecureSession, &wifi_SecureSocket, wifi_sendSecureData, wifi_receiveSecureData, NULL);

    int result = mbedtls_ssl_handshake(&wifi_SecureSession);
    while(result != 0)
    {
        if((result == MBEDTLS_ERR_SSL_WANT_READ) || (result == MBEDTLS_ERR_SSL_WANT_WRITE))
        {
            const int waitResult = wifi_waitForSocket(generation, deadline, (result == MBEDTLS_ERR_SSL_WANT_READ) ? ZSOCK_POLLIN : ZSOCK_POLLOUT);
            if(waitResult != 0)
            {
                *cause = (waitResult == -ETIMEDOUT)   ? WIFI_SECURE_CONNECTION_CAUSE_TIMEOUT
                         : (waitResult == -ECANCELED) ? WIFI_SECURE_CONNECTION_CAUSE_CANCELLED
                                                      : WIFI_SECURE_CONNECTION_CAUSE_TCP;
                return waitResult;
            }
        }
        else if((result == MBEDTLS_ERR_SSL_CRYPTO_IN_PROGRESS) || (result == MBEDTLS_ERR_SSL_ASYNC_IN_PROGRESS))
        {
            if(!wifi_isSecureConnectionAdmitted(generation))
            {
                *cause = WIFI_SECURE_CONNECTION_CAUSE_CANCELLED;
                return -ECANCELED;
            }
        }
        else
        {
            break;
        }
        result = mbedtls_ssl_handshake(&wifi_SecureSession);
    }

    if(result == 0)
    {
        return 0;
    }

    const uint32_t verification = mbedtls_ssl_get_verify_result(&wifi_SecureSession);
    if((result == MBEDTLS_ERR_X509_CERT_VERIFY_FAILED) || ((verification != 0U) && (verification != (uint32_t)-1)))
    {
        LOG_WRN("Server verification failed (flags 0x%x)", verification);
        *cause = WIFI_SECURE_CONNECTION_CAUSE_TRUST;
        return -EACCES;
    }

    LOG_WRN("TLS handshake failed (-0x%04x)", (unsigned int)-result);
    *cause = WIFI_SECURE_CONNECTION_CAUSE_TLS;
    return -EPROTO;
}

static int wifi_writeSecureBytes(uint32_t generation, k_timepoint_t deadline, const uint8_t *data, size_t length)
{
    size_t written = 0U;
    int result = 0;

    while((result == 0) && (written < length))
    {
        if(!wifi_isSecureConnectionAdmitted(generation))
        {
            return -ECANCELED;
        }
        if(sys_timepoint_expired(deadline))
        {
            return -ETIMEDOUT;
        }

        const int accepted = mbedtls_ssl_write(&wifi_SecureSession, &data[written], length - written);
        if(accepted > 0)
        {
            written += (size_t)accepted;
        }
        else if((accepted == MBEDTLS_ERR_SSL_WANT_WRITE) || (accepted == MBEDTLS_ERR_SSL_WANT_READ))
        {
            result = wifi_waitForSocket(generation, deadline, (accepted == MBEDTLS_ERR_SSL_WANT_WRITE) ? ZSOCK_POLLOUT : ZSOCK_POLLIN);
        }
        else
        {
            result = -ECONNRESET;
        }
    }
    return result;
}

static int wifi_readSecureResponse(uint32_t generation, k_timepoint_t deadline, bool *hasReceived)
{
    struct wifi_http_reader reader;
    uint8_t chunk[WIFI_SECURE_RECEIVE_CHUNK_SIZE];
    int result = -EAGAIN;

    *hasReceived = false;
    wifi_beginHttpResponse(&reader, wifi_SecureResponse);

    while(result == -EAGAIN)
    {
        const int received = mbedtls_ssl_read(&wifi_SecureSession, chunk, sizeof(chunk));
        if(received > 0)
        {
            size_t consumed = 0U;
            *hasReceived = true;
            result = wifi_readHttpResponse(&reader, chunk, (size_t)received, &consumed);
        }
        else if((received == MBEDTLS_ERR_SSL_WANT_READ) || (received == MBEDTLS_ERR_SSL_WANT_WRITE))
        {
            const int waitResult = wifi_waitForSocket(generation, deadline, (received == MBEDTLS_ERR_SSL_WANT_READ) ? ZSOCK_POLLIN : ZSOCK_POLLOUT);
            if(waitResult != 0)
            {
                result = waitResult;
            }
        }
        else if(received == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET)
        {
            /* TLS 1.3 post-handshake message; continue reading. */
        }
        else if((received == 0) || (received == MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY) || (received == MBEDTLS_ERR_SSL_CONN_EOF))
        {
            result = *hasReceived ? wifi_finishHttpResponse(&reader) : -ENOTCONN;
        }
        else
        {
            result = -ECONNRESET;
        }

        if(result == -EAGAIN)
        {
            if(!wifi_isSecureConnectionAdmitted(generation))
            {
                result = -ECANCELED;
            }
            else if(sys_timepoint_expired(deadline))
            {
                result = -ETIMEDOUT;
            }
        }
    }

    return ((result == -ECONNRESET) && !*hasReceived) ? -ENOTCONN : result;
}

static void wifi_runSecureExchange(uint32_t generation, k_timepoint_t deadline)
{
    bool hasReceived = false;
    int result = wifi_writeSecureBytes(generation, deadline, (const uint8_t *)wifi_SecureRequestHead, wifi_SecureRequestHeadLength);
    if(result == 0)
    {
        result = wifi_writeSecureBytes(generation, deadline, (const uint8_t *)wifi_SecureRequest->body, wifi_SecureRequest->bodyLength);
    }
    if(result == -ECONNRESET)
    {
        result = -ENOTCONN;
    }
    if(result == 0)
    {
        result = wifi_readSecureResponse(generation, deadline, &hasReceived);
    }

    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
    const bool isCurrent = wifi_isSecureConnectionCurrent(generation);
    const bool isKept = (result == 0) && isCurrent && wifi_SecureResponse->keepsConnection && (mbedtls_ssl_get_bytes_avail(&wifi_SecureSession) == 0U);
    if(isKept)
    {
        wifi_publishSecureResult(generation, 0, WIFI_SECURE_CONNECTION_CAUSE_NONE);
    }
    else
    {
        wifi_SecureConnectionIsRetained = false;
        wifi_SecureResponse->keepsConnection = false;
        if((result == 0) && !isCurrent)
        {
            result = -ECANCELED;
        }
    }
    (void)k_mutex_unlock(&wifi_SecureLock);

    if(!isKept)
    {
        const int releaseResult = wifi_releaseSecureResources();
        if(releaseResult != 0)
        {
            LOG_ERR("Secure exchange release failed (%d)", releaseResult);
            return;
        }
        wifi_publishSecureResult(generation, result, WIFI_SECURE_CONNECTION_CAUSE_NONE);
    }
}

static void wifi_runSecureConnection(struct k_work *work)
{
    ARG_UNUSED(work);

    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
    const uint32_t generation = wifi_SecureGeneration;
    const k_timepoint_t deadline = wifi_SecureDeadline;
    const enum wifi_secure_operation operation = wifi_SecureOperation;
    const bool isClaimed = (wifi_SecureState == WIFI_SECURE_PENDING) && !wifi_SecureIsClaimed;
    if(isClaimed)
    {
        wifi_SecureIsClaimed = true;
    }
    (void)k_mutex_unlock(&wifi_SecureLock);

    if(!isClaimed)
    {
        return;
    }
    if(operation == WIFI_SECURE_OPERATION_EXCHANGE)
    {
        wifi_runSecureExchange(generation, deadline);
        return;
    }

    enum wifi_secure_connection_cause cause = WIFI_SECURE_CONNECTION_CAUSE_NONE;
    struct net_sockaddr_in address = {0};

    int result = wifi_resolveSecureServer(generation, deadline, &address);
    if(result != 0)
    {
        cause = (result == -ETIMEDOUT) ? WIFI_SECURE_CONNECTION_CAUSE_TIMEOUT : WIFI_SECURE_CONNECTION_CAUSE_RESOLUTION;
    }
    if(result == 0)
    {
        result = wifi_connectSecureSocket(generation, deadline, &address);
        if(result != 0)
        {
            cause = (result == -ETIMEDOUT) ? WIFI_SECURE_CONNECTION_CAUSE_TIMEOUT : WIFI_SECURE_CONNECTION_CAUSE_TCP;
        }
    }
    if(result == 0)
    {
        result = wifi_runHandshake(generation, deadline, &cause);
    }
    if(result == 0)
    {
        result = wifi_releaseLookup(&wifi_SecureServerLookup);
        if(result != 0)
        {
            cause = WIFI_SECURE_CONNECTION_CAUSE_RESOLUTION;
        }
    }

    if(result == 0)
    {
        (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
        const bool isAdmitted = wifi_isSecureConnectionCurrent(generation);
        if(isAdmitted)
        {
            wifi_SecureConnectionIsRetained = true;
            wifi_publishSecureResult(generation, 0, WIFI_SECURE_CONNECTION_CAUSE_NONE);
        }
        (void)k_mutex_unlock(&wifi_SecureLock);
        if(isAdmitted)
        {
            return;
        }
        result = -ECANCELED;
    }

    const int releaseResult = wifi_releaseSecureResources();
    if(releaseResult != 0)
    {
        LOG_ERR("Secure connection release failed (%d)", releaseResult);
        return;
    }
    wifi_publishSecureResult(generation, result, cause);
}

static int wifi_submitSecureOperation(enum wifi_secure_operation operation, k_timepoint_t deadline)
{
    const int result = k_work_submit_to_queue(&wifi_SecureQueue, &wifi_SecureWork);
    if(result < 0)
    {
        return result;
    }
    wifi_SecureGeneration++;
    wifi_SecureIsClaimed = false;
    wifi_SecureDeadline = deadline;
    wifi_SecureOperation = operation;
    wifi_SecureState = WIFI_SECURE_PENDING;
    (void)k_event_clear(&wifi_SecureEvents, WIFI_SECURE_EVENT_COMPLETED);
    return 0;
}

static int wifi_waitForSecureOperation(enum wifi_secure_operation operation, enum wifi_secure_connection_cause *cause, k_timeout_t timeout)
{
    const k_timepoint_t deadline = sys_timepoint_calc(timeout);
    if(k_mutex_lock(&wifi_SecureLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -EAGAIN;
    }
    const enum wifi_secure_state stateBeforeWait = wifi_SecureState;
    const uint32_t awaitedGeneration = wifi_SecureGeneration;
    const bool isAwaited = (stateBeforeWait != WIFI_SECURE_IDLE) && (wifi_SecureOperation == operation);
    (void)k_mutex_unlock(&wifi_SecureLock);

    if(!isAwaited)
    {
        return -EINVAL;
    }
    if(stateBeforeWait != WIFI_SECURE_COMPLETED)
    {
        (void)k_event_wait(&wifi_SecureEvents, WIFI_SECURE_EVENT_COMPLETED, false, sys_timepoint_timeout(deadline));
    }

    if(k_mutex_lock(&wifi_SecureLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -EAGAIN;
    }

    int result = -EAGAIN;
    if(wifi_SecureGeneration != awaitedGeneration)
    {
        result = -ECANCELED;
    }
    else if(wifi_SecureState == WIFI_SECURE_COMPLETED)
    {
        result = wifi_SecureResult;
        *cause = wifi_SecureCause;
    }
    (void)k_mutex_unlock(&wifi_SecureLock);
    return result;
}

static int wifi_parseBaseUrl(const char *baseUrl)
{
    static const char scheme[] = "https://";
    if(strncmp(baseUrl, scheme, sizeof(scheme) - 1U) != 0)
    {
        return -EINVAL;
    }

    const char *host = baseUrl + (sizeof(scheme) - 1U);
    if(*host == '[')
    {
        return -EINVAL;
    }

    const size_t hostLength = strcspn(host, ":/");
    if((hostLength == 0U) || (hostLength > WIFI_SECURE_HOST_MAX_LENGTH))
    {
        return -EINVAL;
    }

    uint32_t port = WIFI_SECURE_DEFAULT_PORT;
    const char *path = host + hostLength;
    if(*path == ':')
    {
        port = 0U;
        const char *digit = path + 1;
        while((*digit >= '0') && (*digit <= '9') && (port <= 65535U))
        {
            port = (port * 10U) + (uint32_t)(*digit - '0');
            digit++;
        }
        if((digit == (path + 1)) || (port == 0U) || (port > 65535U) || ((*digit != '\0') && (*digit != '/')))
        {
            return -EINVAL;
        }
        path = digit;
    }

    size_t pathLength = strlen(path);
    if((pathLength > 0U) && (path[pathLength - 1U] == '/'))
    {
        pathLength--;
    }
    if(pathLength > WIFI_SECURE_BASE_PATH_MAX_LENGTH)
    {
        return -EINVAL;
    }

    (void)memcpy(wifi_SecureHost, host, hostLength);
    wifi_SecureHost[hostLength] = '\0';
    wifi_SecurePort = (uint16_t)port;
    (void)memcpy(wifi_SecureBasePath, path, pathLength);
    wifi_SecureBasePath[pathLength] = '\0';

    struct net_in_addr literal = {0};
    wifi_SecureHostIsAddress = (net_addr_pton(NET_AF_INET, wifi_SecureHost, &literal) == 0);
    if(wifi_SecureHostIsAddress)
    {
        wifi_SecureHostAddress = (struct net_sockaddr_in){.sin_family = NET_AF_INET, .sin_addr = literal};
    }
    return 0;
}

static int wifi_checkSubjectAlternativeName(const mbedtls_x509_crt *certificate)
{
    /* RFC 9525 excludes Common Name fallback; require a SAN extension matching host. */
    if(mbedtls_x509_crt_has_ext_type(certificate, MBEDTLS_X509_EXT_SUBJECT_ALT_NAME) == 0)
    {
        return -EBADMSG;
    }

    const size_t hostLength = strlen(wifi_SecureHost);
    for(const mbedtls_x509_sequence *entry = &certificate->subject_alt_names; entry != NULL; entry = entry->next)
    {
        mbedtls_x509_subject_alternative_name name;
        if(mbedtls_x509_parse_subject_alt_name(&entry->buf, &name) != 0)
        {
            continue;
        }

        const mbedtls_x509_buf *value = &name.san.unstructured_name;
        const bool isMatched = ((name.type == MBEDTLS_X509_SAN_DNS_NAME) && !wifi_SecureHostIsAddress && (value->len == hostLength) &&
                                (strncasecmp((const char *)value->p, wifi_SecureHost, hostLength) == 0)) ||
                               ((name.type == MBEDTLS_X509_SAN_IP_ADDRESS) && wifi_SecureHostIsAddress &&
                                (value->len == sizeof(wifi_SecureHostAddress.sin_addr.s4_addr)) &&
                                (memcmp(value->p, wifi_SecureHostAddress.sin_addr.s4_addr, value->len) == 0));
        mbedtls_x509_free_subject_alt_name(&name);
        if(isMatched)
        {
            return 0;
        }
    }
    return -EBADMSG;
}

static int64_t wifi_convertCertificateTime(const mbedtls_x509_time *time)
{
    struct tm calendar = {
        .tm_year = time->year - 1900,
        .tm_mon = time->mon - 1,
        .tm_mday = time->day,
        .tm_hour = time->hour,
        .tm_min = time->min,
        .tm_sec = time->sec,
    };
    return timeutil_timegm64(&calendar);
}

int wifi_configureSecureServer(const char *baseUrl, const char *certificate, size_t certificateLength, struct wifi_secure_server *server)
{
    if((baseUrl == NULL) || (certificate == NULL) || (certificateLength == 0U) || (server == NULL))
    {
        return -EINVAL;
    }
    if(wifi_SecureServerIsConfigured)
    {
        return -EALREADY;
    }

    int result = wifi_parseBaseUrl(baseUrl);
    if(result != 0)
    {
        LOG_WRN("Server base URL unusable (%d)", result);
        return result;
    }
    if(psa_crypto_init() != PSA_SUCCESS)
    {
        return -EIO;
    }

    mbedtls_x509_crt_init(&wifi_TrustedCertificate);
    result = mbedtls_x509_crt_parse(&wifi_TrustedCertificate, (const unsigned char *)certificate, certificateLength);
    if((result != 0) || (wifi_TrustedCertificate.next != NULL))
    {
        LOG_WRN("Server certificate unusable (-0x%04x)", (unsigned int)-result);
        mbedtls_x509_crt_free(&wifi_TrustedCertificate);
        return -EBADMSG;
    }

    result = wifi_checkSubjectAlternativeName(&wifi_TrustedCertificate);
    if(result != 0)
    {
        LOG_WRN("Server certificate has no Subject Alternative Name for %s", wifi_SecureHost);
        mbedtls_x509_crt_free(&wifi_TrustedCertificate);
        return result;
    }

    mbedtls_ssl_config_init(&wifi_SecureConfiguration);
    if(mbedtls_ssl_config_defaults(&wifi_SecureConfiguration, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT) != 0)
    {
        mbedtls_x509_crt_free(&wifi_TrustedCertificate);
        mbedtls_ssl_config_free(&wifi_SecureConfiguration);
        return -ENOMEM;
    }

    mbedtls_ssl_conf_min_tls_version(&wifi_SecureConfiguration, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_conf_max_tls_version(&wifi_SecureConfiguration, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_conf_authmode(&wifi_SecureConfiguration, MBEDTLS_SSL_VERIFY_REQUIRED);
    mbedtls_ssl_conf_ca_chain(&wifi_SecureConfiguration, &wifi_TrustedCertificate, NULL);

    wifi_SecureServer.validFromUtcSeconds = wifi_convertCertificateTime(&wifi_TrustedCertificate.valid_from);
    wifi_SecureServer.validUntilUtcSeconds = wifi_convertCertificateTime(&wifi_TrustedCertificate.valid_to);
    *server = wifi_SecureServer;

    const struct k_work_queue_config queueConfiguration = {.name = "wifi_secure_connection"};
    k_work_init(&wifi_SecureWork, wifi_runSecureConnection);
    k_work_queue_start(&wifi_SecureQueue, wifi_SecureStack, K_THREAD_STACK_SIZEOF(wifi_SecureStack), WIFI_SECURE_PRIORITY, &queueConfiguration);
    wifi_SecureServerIsConfigured = true;
    return 0;
}

int wifi_startSecureConnection(k_timepoint_t deadline)
{
    if(!wifi_SecureServerIsConfigured)
    {
        return -ENOENT;
    }

    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
    int result = ((wifi_SecureState == WIFI_SECURE_PENDING) || (wifi_SecureState == WIFI_SECURE_CANCELLING) || wifi_SecureConnectionIsRetained)
                     ? -EBUSY
                     : wifi_submitSecureOperation(WIFI_SECURE_OPERATION_CONNECT, deadline);
    (void)k_mutex_unlock(&wifi_SecureLock);
    return result;
}

int wifi_waitForSecureConnection(enum wifi_secure_connection_cause *cause, k_timeout_t timeout)
{
    return (cause != NULL) ? wifi_waitForSecureOperation(WIFI_SECURE_OPERATION_CONNECT, cause, timeout) : -EINVAL;
}

int wifi_cancelSecureConnection(void)
{
    const k_timepoint_t deadline = sys_timepoint_calc(K_MSEC(WIFI_SECURE_CANCEL_TIMEOUT_MS));
    if(k_mutex_lock(&wifi_SecureLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -ETIMEDOUT;
    }

    const uint32_t generation = wifi_SecureGeneration;
    bool isWithdrawnBeforeWorker = false;
    if(wifi_SecureState == WIFI_SECURE_PENDING)
    {
        wifi_SecureState = WIFI_SECURE_CANCELLING;
        isWithdrawnBeforeWorker = !wifi_SecureIsClaimed;
    }
    const bool isWorkerReleasing = (wifi_SecureState == WIFI_SECURE_CANCELLING) && !isWithdrawnBeforeWorker;
    (void)k_mutex_unlock(&wifi_SecureLock);

    if(isWithdrawnBeforeWorker)
    {
        wifi_publishSecureResult(generation, -ECANCELED, WIFI_SECURE_CONNECTION_CAUSE_CANCELLED);
    }
    else if(isWorkerReleasing)
    {
        (void)k_event_wait(&wifi_SecureEvents, WIFI_SECURE_EVENT_COMPLETED, false, sys_timepoint_timeout(deadline));
    }

    if(k_mutex_lock(&wifi_SecureLock, sys_timepoint_timeout(deadline)) != 0)
    {
        return -ETIMEDOUT;
    }
    const int result = (wifi_SecureState == WIFI_SECURE_CANCELLING) ? -ETIMEDOUT : 0;
    (void)k_mutex_unlock(&wifi_SecureLock);
    return result;
}

int wifi_closeSecureConnection(void)
{
    int result = 0;
    bool isRetained = false;

    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
    if((wifi_SecureState == WIFI_SECURE_PENDING) || (wifi_SecureState == WIFI_SECURE_CANCELLING))
    {
        result = wifi_SecureConnectionIsRetained ? -EBUSY : 0;
    }
    else
    {
        isRetained = wifi_SecureConnectionIsRetained;
        wifi_SecureConnectionIsRetained = false;
    }
    (void)k_mutex_unlock(&wifi_SecureLock);

    if(isRetained)
    {
        (void)mbedtls_ssl_close_notify(&wifi_SecureSession);
        (void)wifi_releaseSecureResources();
    }
    return result;
}

int wifi_startSecureExchange(const struct wifi_http_request *request, struct wifi_http_response *response, k_timepoint_t deadline)
{
    if(!wifi_SecureServerIsConfigured)
    {
        return -ENOENT;
    }
    if((request == NULL) || (response == NULL))
    {
        return -EINVAL;
    }

    int result;
    (void)k_mutex_lock(&wifi_SecureLock, K_FOREVER);
    if((wifi_SecureState == WIFI_SECURE_PENDING) || (wifi_SecureState == WIFI_SECURE_CANCELLING))
    {
        result = -EBUSY;
    }
    else if(!wifi_SecureConnectionIsRetained)
    {
        result = -ENOTCONN;
    }
    else if(wifi_buildHttpRequestHead(request, wifi_SecureHost, wifi_SecurePort, wifi_SecureBasePath, wifi_SecureRequestHead, sizeof(wifi_SecureRequestHead), &wifi_SecureRequestHeadLength) != 0)
    {
        result = -EINVAL;
    }
    else
    {
        result = wifi_submitSecureOperation(WIFI_SECURE_OPERATION_EXCHANGE, deadline);
        if(result == 0)
        {
            wifi_SecureRequest = request;
            wifi_SecureResponse = response;
        }
    }
    (void)k_mutex_unlock(&wifi_SecureLock);
    return result;
}

int wifi_waitForSecureExchange(k_timeout_t timeout)
{
    enum wifi_secure_connection_cause cause = WIFI_SECURE_CONNECTION_CAUSE_NONE;
    return wifi_waitForSecureOperation(WIFI_SECURE_OPERATION_EXCHANGE, &cause, timeout);
}

/** @} */
