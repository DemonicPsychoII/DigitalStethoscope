/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_WIFI
 * @{
 * @file
 * HTTP/1.1 framing for the FHIR server. Private to L1_WIFI.
 */

#ifndef L1_WIFI_HTTP_H
#define L1_WIFI_HTTP_H

#include "wifi.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/net/http/parser.h>

#define WIFI_HTTP_HEADER_CAPACITY       (4096U) /**< Aggregate bytes of status text, header names and values. */
#define WIFI_HTTP_REQUEST_HEAD_CAPACITY (1024U) /**< Request line and headers capacity. */

/** Parser state of one response; owned by the caller for the duration of the response. */
struct wifi_http_reader
{
    struct http_parser parser;           /**< Zephyr parser; parser.data points back to this reader. */
    struct wifi_http_response *response; /**< Caller's response; borrowed for the reader's lifetime. */
    size_t headerBytes;                  /**< Status text, header name and value bytes counted so far. */
    char headerName[sizeof("location")]; /**< Current header name in lowercase while it still fits. */
    size_t headerNameLength;             /**< Bytes of the current header name seen so far. */
    bool isInHeaderValue;                /**< Last header callback delivered value bytes. */
    bool isReadingLocation;              /**< Current header value belongs to Location. */
    size_t locationLength;               /**< Bytes of Location value kept. */
    bool isComplete;                     /**< The whole message was parsed. */
    int failure;                         /**< 0, or the first error a callback reported. */
};

/** Build conditional POST request line and headers into @p head; returns 0, -EINVAL or -ENOSPC. */
int wifi_buildHttpRequestHead(const struct wifi_http_request *request, const char *host, uint16_t port, const char *basePath, char *head, size_t capacity, size_t *length);

/** Initialize @p reader and clear @p response for a new HTTP response. */
void wifi_beginHttpResponse(struct wifi_http_reader *reader, struct wifi_http_response *response);

/** Feed received bytes into @p reader; returns -EAGAIN, 0 on complete, -EMSGSIZE or -EBADMSG. */
int wifi_readHttpResponse(struct wifi_http_reader *reader, const uint8_t *data, size_t length, size_t *consumed);

/** Signal connection close to @p reader; returns 0 if complete or -EBADMSG if truncated/failed. */
int wifi_finishHttpResponse(struct wifi_http_reader *reader);

#endif /* L1_WIFI_HTTP_H */

/** @} */
