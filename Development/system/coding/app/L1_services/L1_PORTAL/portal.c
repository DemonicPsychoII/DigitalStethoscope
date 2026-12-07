/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_PORTAL
 * @{
 * @file
 * Implementation of the L1_PORTAL module: the Wi-Fi setup page.
 */

#include "portal.h"

#include <errno.h>
#include <string.h>

#include <zephyr/logging/log.h>
#include <zephyr/net/http/server.h>
#include <zephyr/net/http/service.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#define PORTAL_HTTP_PORT                              (80)
#define PORTAL_HTTP_BACKLOG                           (4)
#define PORTAL_REQUEST_QUEUE_LENGTH                   (4)
#define PORTAL_FORM_SIZE                              (320) /**< URL-encoded "network=<name>&password=<password>", worst case 306 bytes. */
#define PORTAL_SERVER_TRANSITION_TIMEOUT_MILLISECONDS (1000)
#define PORTAL_RESPONSE_SIZE                          (2048)

#define PORTAL_POST_DETAIL(callback, data)                       \
    {                                                            \
        .common = {                                              \
            .bitmask_of_supported_http_methods = BIT(HTTP_POST), \
            .type = HTTP_RESOURCE_TYPE_DYNAMIC,                  \
            .content_type = "application/json",                  \
        },                                                       \
        .cb = (callback),                                        \
        .user_data = (void *)(data),                             \
    }

LOG_MODULE_REGISTER(portal, LOG_LEVEL_INF);

BUILD_ASSERT(PORTAL_RESPONSE_SIZE >= (WIFI_SCAN_LIST_SIZE * (2 * WIFI_SSID_MAX_LEN + 40) + 256), "Status JSON buffer must hold all escaped names");

static const char portal_Page[] = {
#include "portal.html.inc"
    0};

static const char *const portal_StatusNames[] = {
    [PORTAL_STATUS_SCANNING] = "scanning",
    [PORTAL_STATUS_SELECTING] = "selecting",
    [PORTAL_STATUS_CONNECTING] = "connecting",
    [PORTAL_STATUS_CONNECT_FAILED] = "connect_failed",
    [PORTAL_STATUS_CONNECTED] = "connected",
    [PORTAL_STATUS_SAVE_FAILED] = "save_failed",
    [PORTAL_STATUS_CLOSING] = "closing",
};

static const enum portal_request_type portal_RescanType = PORTAL_REQUEST_RESCAN;
static const enum portal_request_type portal_CancelType = PORTAL_REQUEST_CANCEL;
static const enum portal_request_type portal_ActivityType = PORTAL_REQUEST_ACTIVITY;
static const struct http_header portal_RetryAfterHeader = {"Retry-After", "1"};

static struct portal_request portal_RequestQueue[PORTAL_REQUEST_QUEUE_LENGTH];
static size_t portal_RequestReadIndex;
static size_t portal_RequestWriteIndex;
static size_t portal_RequestCount;
K_SEM_DEFINE(portal_RequestAvailable, 0, PORTAL_REQUEST_QUEUE_LENGTH);
K_MUTEX_DEFINE(portal_Lock);

static struct wifi_scan_entry portal_Networks[WIFI_SCAN_LIST_SIZE];
static size_t portal_NetworkCount;
static enum portal_status portal_Status = PORTAL_STATUS_SELECTING;
static bool portal_ServerStopIsConfirmed = true;
static bool portal_ServerHasListener;
static bool portal_SelectionIsReady;
static bool portal_IsOpen;
static int portal_Error;
static char portal_Address[WIFI_ADDRESS_SIZE];

static char portal_Response[PORTAL_RESPONSE_SIZE];
static char portal_Form[PORTAL_FORM_SIZE + 1];
static struct http_client_ctx *portal_FormClient;
static size_t portal_FormLength;
static bool portal_FormIsTooLong;

static uint16_t portal_HTTPPort = PORTAL_HTTP_PORT;

static void portal_clearSecret(void *data, size_t size)
{
    /* Volatile writes prevent dead-store elimination of credential erasure. */
    volatile unsigned char *destination = data;
    for(size_t index = 0U; index < size; index++)
    {
        destination[index] = 0U;
    }
}

static void portal_resetForm(bool clearClient)
{
    portal_clearSecret(portal_Form, sizeof(portal_Form));
    portal_FormLength = 0U;
    portal_FormIsTooLong = false;
    if(clearClient)
    {
        portal_FormClient = NULL;
    }
}

static void portal_resetQueue(void)
{
    portal_clearSecret(portal_RequestQueue, sizeof(portal_RequestQueue));
    portal_RequestReadIndex = 0U;
    portal_RequestWriteIndex = 0U;
    portal_RequestCount = 0U;
    k_sem_reset(&portal_RequestAvailable);
}

static void portal_finishJsonResponse(struct http_response_ctx *responseContext, enum http_status status)
{
    responseContext->status = status;
    if(status == HTTP_503_SERVICE_UNAVAILABLE)
    {
        responseContext->headers = &portal_RetryAfterHeader;
        responseContext->header_count = 1U;
    }
    responseContext->body = (const uint8_t *)"{}";
    responseContext->body_len = 2U;
    responseContext->final_chunk = true;
}

static const char *portal_describeError(int error)
{
    switch(error)
    {
    case 0:
        return "";
    case -EINVAL:
        return "Invalid network or password.";
    case -EACCES:
        return "Wrong password.";
    case -ENOENT:
        return "Network not found.";
    case -ETIMEDOUT:
        return "No answer from the network.";
    case -ECONNREFUSED:
        return "The network refused the connection.";
    default:
        return "Unexpected error; the serial log has the details.";
    }
}

static void portal_appendEscapedName(size_t *length, const char *name)
{
    for(const char *character = name; *character != '\0'; character++)
    {
        const unsigned char byte = (unsigned char)*character;
        if((*character == '"') || (*character == '\\'))
        {
            if((*length + 2U) >= sizeof(portal_Response))
            {
                break;
            }
            portal_Response[(*length)++] = '\\';
            portal_Response[(*length)++] = *character;
        }
        else
        {
            if((*length + 1U) >= sizeof(portal_Response))
            {
                break;
            }
            /* JSON does not allow raw control characters. */
            portal_Response[(*length)++] = (byte < 0x20U) ? '?' : *character;
        }
    }
    portal_Response[*length] = '\0';
}

static bool portal_readFormValue(const char *form, const char *key, char *value, size_t valueSize)
{
    const size_t keyLength = strlen(key);
    const char *field = form;

    while(field != NULL)
    {
        if((strncmp(field, key, keyLength) == 0) && (field[keyLength] == '='))
        {
            break;
        }
        field = strchr(field, '&');
        if(field != NULL)
        {
            field++;
        }
    }
    if(field == NULL)
    {
        return false;
    }

    const char *source = &field[keyLength + 1U];
    size_t length = 0U;
    while((*source != '\0') && (*source != '&'))
    {
        char character = *source;
        if(character == '+')
        {
            character = ' ';
        }
        else if(character == '%')
        {
            uint8_t high = 0U;
            uint8_t low = 0U;
            if((source[1] == '\0') || (source[2] == '\0') || (char2hex(source[1], &high) != 0) || (char2hex(source[2], &low) != 0))
            {
                return false;
            }
            character = (char)((high << 4) | low);
            source += 2;
        }

        /* Reject embedded NUL and overflow. */
        if((character == '\0') || ((length + 1U) >= valueSize))
        {
            return false;
        }
        value[length++] = character;
        source++;
    }

    value[length] = '\0';
    return true;
}

static enum http_status portal_queueRequest(const struct portal_request *request, enum portal_status newStatus)
{
    enum http_status response = HTTP_409_CONFLICT;

    (void)k_mutex_lock(&portal_Lock, K_FOREVER);

    if(request->type == PORTAL_REQUEST_ACTIVITY)
    {
        newStatus = portal_Status;
    }

    const bool isSelection = (portal_Status == PORTAL_STATUS_SELECTING) || (portal_Status == PORTAL_STATUS_CONNECT_FAILED);
    const bool isFailedJoinRescan = (request->type == PORTAL_REQUEST_RESCAN) && (portal_Status == PORTAL_STATUS_CONNECT_FAILED);
    if(portal_IsOpen && isSelection && (portal_SelectionIsReady || isFailedJoinRescan))
    {
        if(portal_RequestCount < PORTAL_REQUEST_QUEUE_LENGTH)
        {
            portal_RequestQueue[portal_RequestWriteIndex] = *request;
            portal_RequestWriteIndex = (portal_RequestWriteIndex + 1U) % PORTAL_REQUEST_QUEUE_LENGTH;
            portal_RequestCount++;
            k_sem_give(&portal_RequestAvailable);
            if((newStatus != PORTAL_STATUS_SELECTING) && (newStatus != PORTAL_STATUS_CONNECT_FAILED))
            {
                portal_SelectionIsReady = false;
            }
            if(newStatus != portal_Status)
            {
                portal_Status = newStatus;
                portal_Error = 0;
            }
            response = HTTP_202_ACCEPTED;
        }
        else
        {
            response = HTTP_503_SERVICE_UNAVAILABLE;
        }
    }

    (void)k_mutex_unlock(&portal_Lock);
    return response;
}

static int portal_sendStatus(struct http_client_ctx *client, enum http_transaction_status status, const struct http_request_ctx *requestContext, struct http_response_ctx *responseContext, void *userData)
{
    ARG_UNUSED(client);
    ARG_UNUSED(requestContext);
    ARG_UNUSED(userData);

    if(status != HTTP_SERVER_REQUEST_DATA_FINAL)
    {
        return 0;
    }

    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    int written = snprintk(portal_Response,
                           sizeof(portal_Response),
                           "{\"status\":\"%s\",\"cause\":\"%s\",\"address\":\"%s\",\"networks\":[",
                           portal_StatusNames[portal_Status],
                           portal_describeError(portal_Error),
                           portal_Address);
    size_t length = (written > 0) ? MIN((size_t)written, sizeof(portal_Response) - 1U) : 0U;

    for(size_t index = 0U; index < portal_NetworkCount; index++)
    {
        written = snprintk(&portal_Response[length], sizeof(portal_Response) - length, "%s{\"name\":\"", (index == 0U) ? "" : ",");
        if(written > 0)
        {
            length += MIN((size_t)written, sizeof(portal_Response) - 1U - length);
        }
        portal_appendEscapedName(&length, portal_Networks[index].name);
        written = snprintk(&portal_Response[length],
                           sizeof(portal_Response) - length,
                           "\",\"password\":%s}",
                           portal_Networks[index].needsPassword ? "true" : "false");
        if(written > 0)
        {
            length += MIN((size_t)written, sizeof(portal_Response) - 1U - length);
        }
    }
    (void)k_mutex_unlock(&portal_Lock);

    written = snprintk(&portal_Response[length], sizeof(portal_Response) - length, "]}");
    if(written > 0)
    {
        length += MIN((size_t)written, sizeof(portal_Response) - 1U - length);
    }

    responseContext->body = (const uint8_t *)portal_Response;
    responseContext->body_len = length;
    responseContext->final_chunk = true;
    return 0;
}

static int portal_receiveConnect(struct http_client_ctx *client, enum http_transaction_status status, const struct http_request_ctx *requestContext, struct http_response_ctx *responseContext, void *userData)
{
    ARG_UNUSED(userData);
    (void)k_mutex_lock(&portal_Lock, K_FOREVER);

    const bool isCompletion = (status == HTTP_SERVER_TRANSACTION_ABORTED) || (status == HTTP_SERVER_TRANSACTION_COMPLETE);
    if((portal_FormClient != NULL) && (portal_FormClient != client))
    {
        if(!isCompletion)
        {
            responseContext->status = HTTP_409_CONFLICT;
            responseContext->final_chunk = true;
        }
        (void)k_mutex_unlock(&portal_Lock);
        return 0;
    }
    if(isCompletion)
    {
        portal_resetForm(true);
        (void)k_mutex_unlock(&portal_Lock);
        return 0;
    }
    if(!portal_IsOpen || !portal_SelectionIsReady ||
       ((portal_Status != PORTAL_STATUS_SELECTING) && (portal_Status != PORTAL_STATUS_CONNECT_FAILED)))
    {
        responseContext->status = HTTP_409_CONFLICT;
        responseContext->final_chunk = true;
        portal_resetForm(true);
        (void)k_mutex_unlock(&portal_Lock);
        return 0;
    }

    portal_FormClient = client;
    if(requestContext->data_len <= (PORTAL_FORM_SIZE - portal_FormLength))
    {
        (void)memcpy(&portal_Form[portal_FormLength], requestContext->data, requestContext->data_len);
        portal_FormLength += requestContext->data_len;
        portal_Form[portal_FormLength] = '\0';
    }
    else
    {
        portal_FormIsTooLong = true;
    }

    if(status != HTTP_SERVER_REQUEST_DATA_FINAL)
    {
        (void)k_mutex_unlock(&portal_Lock);
        return 0;
    }

    struct portal_request request = {.type = PORTAL_REQUEST_CONNECT};
    const enum http_status rejectionStatus = portal_FormIsTooLong ? HTTP_413_PAYLOAD_TOO_LARGE : HTTP_400_BAD_REQUEST;
    const bool isValid = !portal_FormIsTooLong &&
                         portal_readFormValue(portal_Form, "network", request.network.name, sizeof(request.network.name)) &&
                         portal_readFormValue(portal_Form, "password", request.network.password, sizeof(request.network.password)) &&
                         wifi_isValidNetwork(&request.network);
    bool isListed = false;
    for(size_t index = 0U; isValid && (index < portal_NetworkCount); index++)
    {
        if(strcmp(request.network.name, portal_Networks[index].name) == 0)
        {
            isListed = portal_Networks[index].needsPassword == (request.network.password[0] != '\0');
            break;
        }
    }
    portal_resetForm(false);
    (void)k_mutex_unlock(&portal_Lock);

    portal_finishJsonResponse(responseContext, (isValid && isListed) ? portal_queueRequest(&request, PORTAL_STATUS_CONNECTING) : rejectionStatus);
    portal_clearSecret(&request, sizeof(request));
    return 0;
}

static int portal_receiveCommand(struct http_client_ctx *client, enum http_transaction_status status, const struct http_request_ctx *requestContext, struct http_response_ctx *responseContext, void *userData)
{
    ARG_UNUSED(client);
    ARG_UNUSED(requestContext);

    if(status != HTTP_SERVER_REQUEST_DATA_FINAL)
    {
        return 0;
    }

    struct portal_request request = {.type = *(const enum portal_request_type *)userData};
    enum portal_status newStatus = PORTAL_STATUS_SELECTING;
    if(request.type == PORTAL_REQUEST_RESCAN)
    {
        newStatus = PORTAL_STATUS_SCANNING;
    }
    else if(request.type == PORTAL_REQUEST_CANCEL)
    {
        newStatus = PORTAL_STATUS_CLOSING;
    }

    portal_finishJsonResponse(responseContext, portal_queueRequest(&request, newStatus));
    return 0;
}

static struct http_resource_detail_static portal_PageDetail = {
    .common = {
        .bitmask_of_supported_http_methods = BIT(HTTP_GET),
        .type = HTTP_RESOURCE_TYPE_STATIC,
        .content_type = "text/html",
    },
    .static_data = portal_Page,
    .static_data_len = sizeof(portal_Page) - 1U,
};

static struct http_resource_detail_dynamic portal_StatusDetail = {
    .common = {
        .bitmask_of_supported_http_methods = BIT(HTTP_GET),
        .type = HTTP_RESOURCE_TYPE_DYNAMIC,
        .content_type = "application/json",
    },
    .cb = portal_sendStatus,
};

static struct http_resource_detail_dynamic portal_ConnectDetail = PORTAL_POST_DETAIL(portal_receiveConnect, NULL);
static struct http_resource_detail_dynamic portal_RescanDetail = PORTAL_POST_DETAIL(portal_receiveCommand, &portal_RescanType);
static struct http_resource_detail_dynamic portal_CancelDetail = PORTAL_POST_DETAIL(portal_receiveCommand, &portal_CancelType);
static struct http_resource_detail_dynamic portal_ActivityDetail = PORTAL_POST_DETAIL(portal_receiveCommand, &portal_ActivityType);

/* Bound to the hotspot address only so the page never appears on the clinic network. */
HTTP_SERVICE_DEFINE(portal_service,
                    WIFI_HOTSPOT_ADDRESS,
                    &portal_HTTPPort,
                    CONFIG_HTTP_SERVER_MAX_CLIENTS,
                    PORTAL_HTTP_BACKLOG,
                    NULL,
                    NULL,
                    NULL);

HTTP_RESOURCE_DEFINE(portal_PageResource, portal_service, "/", &portal_PageDetail);
HTTP_RESOURCE_DEFINE(portal_StatusResource, portal_service, "/status", &portal_StatusDetail);
HTTP_RESOURCE_DEFINE(portal_ConnectResource, portal_service, "/connect", &portal_ConnectDetail);
HTTP_RESOURCE_DEFINE(portal_RescanResource, portal_service, "/rescan", &portal_RescanDetail);
HTTP_RESOURCE_DEFINE(portal_CancelResource, portal_service, "/cancel", &portal_CancelDetail);
HTTP_RESOURCE_DEFINE(portal_ActivityResource, portal_service, "/activity", &portal_ActivityDetail);

static bool portal_waitForServerState(bool waitForReady, k_timeout_t timeout)
{
    const k_timepoint_t deadline = sys_timepoint_calc(timeout);

    while(!sys_timepoint_expired(deadline))
    {
        const bool hasListener = *(volatile int *)portal_service.fd >= 0;
        if(waitForReady)
        {
            if(hasListener)
            {
                return true;
            }
        }
        else
        {
            /* The Zephyr HTTP server resets fd only after all client abort callbacks. */
            if(hasListener)
            {
                portal_ServerHasListener = true;
            }
            else if(portal_ServerHasListener)
            {
                return true;
            }
        }
        k_sleep(K_MSEC(10));
    }

    const bool hasListener = *(volatile int *)portal_service.fd >= 0;
    return waitForReady ? hasListener : !hasListener;
}

int portal_start(void)
{
    if(!portal_ServerStopIsConfirmed)
    {
        return -EBUSY;
    }

    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    portal_resetQueue();
    portal_resetForm(true);
    (void)memset(portal_Address, 0, sizeof(portal_Address));
    portal_Error = 0;
    portal_Status = PORTAL_STATUS_SELECTING;
    portal_SelectionIsReady = true;
    portal_IsOpen = true;
    portal_ServerStopIsConfirmed = false;
    portal_ServerHasListener = false;
    (void)k_mutex_unlock(&portal_Lock);

    int result = http_server_start();
    if(result == 0)
    {
        portal_ServerHasListener = portal_waitForServerState(true, K_MSEC(PORTAL_SERVER_TRANSITION_TIMEOUT_MILLISECONDS));
        if(!portal_ServerHasListener)
        {
            result = -ETIMEDOUT;
        }
    }
    if(result != 0)
    {
        (void)k_mutex_lock(&portal_Lock, K_FOREVER);
        portal_IsOpen = false;
        (void)k_mutex_unlock(&portal_Lock);
    }
    return result;
}

int portal_stop(void)
{
    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    portal_IsOpen = false;
    portal_SelectionIsReady = false;
    portal_resetForm(true);
    portal_resetQueue();
    (void)k_mutex_unlock(&portal_Lock);

    if(portal_ServerStopIsConfirmed)
    {
        return 0;
    }

    const int result = http_server_stop();
    if((result != 0) && (result != -EALREADY))
    {
        return result;
    }
    if(!portal_waitForServerState(false, K_MSEC(PORTAL_SERVER_TRANSITION_TIMEOUT_MILLISECONDS)))
    {
        return -ETIMEDOUT;
    }

    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    portal_resetForm(true);
    portal_ServerStopIsConfirmed = true;
    (void)k_mutex_unlock(&portal_Lock);
    return 0;
}

void portal_setNetworks(const struct wifi_scan_entry *list, size_t count)
{
    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    portal_NetworkCount = MIN(count, WIFI_SCAN_LIST_SIZE);
    portal_SelectionIsReady = true;
    (void)memcpy(portal_Networks, list, portal_NetworkCount * sizeof(portal_Networks[0]));
    (void)k_mutex_unlock(&portal_Lock);
}

void portal_setStatus(enum portal_status status, int error)
{
    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    portal_SelectionIsReady = (status == PORTAL_STATUS_SELECTING) || (status == PORTAL_STATUS_CONNECT_FAILED);
    portal_Status = status;
    portal_Error = error;
    (void)k_mutex_unlock(&portal_Lock);
}

void portal_setAddress(const char *address)
{
    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    (void)strncpy(portal_Address, address, sizeof(portal_Address) - 1U);
    (void)k_mutex_unlock(&portal_Lock);
}

int portal_waitForRequest(struct portal_request *request, k_timeout_t timeout)
{
    if(request == NULL)
    {
        return -EINVAL;
    }
    if(k_sem_take(&portal_RequestAvailable, timeout) != 0)
    {
        return -EAGAIN;
    }

    int result = -EAGAIN;
    (void)k_mutex_lock(&portal_Lock, K_FOREVER);
    if(portal_RequestCount != 0U)
    {
        *request = portal_RequestQueue[portal_RequestReadIndex];
        portal_clearSecret(&portal_RequestQueue[portal_RequestReadIndex], sizeof(*request));
        portal_RequestReadIndex = (portal_RequestReadIndex + 1U) % PORTAL_REQUEST_QUEUE_LENGTH;
        portal_RequestCount--;
        result = 0;
    }
    (void)k_mutex_unlock(&portal_Lock);
    return result;
}

/** @} */
