/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_WIFI
 * @{
 * @file
 * HTTP/1.1 request head builder and bounded response reader on Zephyr's http_parser.
 */

#include "wifi_http.h"

#include <ctype.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

#define WIFI_HTTP_LOCATION_NAME "location"

static int wifi_rejectHttpResponse(struct wifi_http_reader *reader, int failure)
{
    if(reader->failure == 0)
    {
        reader->failure = failure;
    }
    return 1;
}

static int wifi_countHttpHeaderBytes(struct wifi_http_reader *reader, size_t length)
{
    if(length > (WIFI_HTTP_HEADER_CAPACITY - reader->headerBytes))
    {
        return wifi_rejectHttpResponse(reader, -EMSGSIZE);
    }
    reader->headerBytes += length;
    return 0;
}

static int wifi_onHttpStatus(struct http_parser *parser, const char *at, size_t length)
{
    (void)at;
    return wifi_countHttpHeaderBytes(parser->data, length);
}

static int wifi_onHttpHeaderField(struct http_parser *parser, const char *at, size_t length)
{
    struct wifi_http_reader *reader = parser->data;
    if(wifi_countHttpHeaderBytes(reader, length) != 0)
    {
        return 1;
    }

    if(reader->isInHeaderValue)
    {
        reader->isInHeaderValue = false;
        reader->isReadingLocation = false;
        reader->headerNameLength = 0U;
    }

    for(size_t index = 0U; index < length; index++)
    {
        if(reader->headerNameLength < sizeof(reader->headerName))
        {
            reader->headerName[reader->headerNameLength] = (char)tolower((unsigned char)at[index]);
        }
        reader->headerNameLength++;
    }
    return 0;
}

static int wifi_onHttpHeaderValue(struct http_parser *parser, const char *at, size_t length)
{
    struct wifi_http_reader *reader = parser->data;
    struct wifi_http_response *response = reader->response;
    if(wifi_countHttpHeaderBytes(reader, length) != 0)
    {
        return 1;
    }

    if(!reader->isInHeaderValue)
    {
        reader->isInHeaderValue = true;
        reader->isReadingLocation = (reader->headerNameLength == (sizeof(WIFI_HTTP_LOCATION_NAME) - 1U)) &&
                                    (memcmp(reader->headerName, WIFI_HTTP_LOCATION_NAME, sizeof(WIFI_HTTP_LOCATION_NAME) - 1U) == 0);
        if(reader->isReadingLocation)
        {
            if(response->hasLocation)
            {
                return wifi_rejectHttpResponse(reader, -EBADMSG);
            }
            response->hasLocation = true;
        }
    }

    if(!reader->isReadingLocation)
    {
        return 0;
    }

    if(length >= (sizeof(response->location) - reader->locationLength))
    {
        return wifi_rejectHttpResponse(reader, -EMSGSIZE);
    }

    (void)memcpy(&response->location[reader->locationLength], at, length);
    reader->locationLength += length;
    response->location[reader->locationLength] = '\0';
    return 0;
}

static int wifi_onHttpBody(struct http_parser *parser, const char *at, size_t length)
{
    struct wifi_http_response *response = ((struct wifi_http_reader *)parser->data)->response;
    if(!response->bodyHasOverflowed && (length <= (sizeof(response->body) - response->bodyLength)))
    {
        (void)memcpy(&response->body[response->bodyLength], at, length);
        response->bodyLength += length;
    }
    else
    {
        /* Keep draining so the message still ends where the server framed it. */
        response->bodyHasOverflowed = true;
    }
    return 0;
}

static int wifi_onHttpMessageComplete(struct http_parser *parser)
{
    struct wifi_http_reader *reader = parser->data;
    struct wifi_http_response *response = reader->response;

    reader->isComplete = true;
    response->status = (uint16_t)parser->status_code;
    response->keepsConnection = (http_should_keep_alive(parser) != 0) && !response->bodyHasOverflowed;

    /* Stop exactly here so bytes behind the message stay unparsed. */
    http_parser_pause(parser, 1);
    return 0;
}

static const struct http_parser_settings wifi_HttpSettings = {
    .on_status = wifi_onHttpStatus,
    .on_header_field = wifi_onHttpHeaderField,
    .on_header_value = wifi_onHttpHeaderValue,
    .on_body = wifi_onHttpBody,
    .on_message_complete = wifi_onHttpMessageComplete,
};

static bool wifi_isVisibleHttpText(const char *text)
{
    if((text == NULL) || (text[0] == '\0'))
    {
        return false;
    }
    for(const char *character = text; *character != '\0'; character++)
    {
        if(isgraph((unsigned char)*character) == 0)
        {
            return false;
        }
    }
    return true;
}

static bool wifi_isHttpResourcePath(const char *text)
{
    if((text == NULL) || (text[0] == '\0'))
    {
        return false;
    }
    for(const char *character = text; *character != '\0'; character++)
    {
        if(isalpha((unsigned char)*character) == 0)
        {
            return false;
        }
    }
    return true;
}

static bool wifi_isHttpBasePath(const char *text)
{
    if(text == NULL)
    {
        return false;
    }
    if(text[0] == '\0')
    {
        return true;
    }
    return (text[0] == '/') && (text[strlen(text) - 1U] != '/');
}

int wifi_buildHttpRequestHead(const struct wifi_http_request *request, const char *host, uint16_t port, const char *basePath, char *head, size_t capacity, size_t *length)
{
    if((head != NULL) && (capacity > 0U))
    {
        head[0] = '\0';
    }
    if(length != NULL)
    {
        *length = 0U;
    }

    /* Visible ASCII only keeps CR and LF out of the head, preventing header injection. */
    if((request == NULL) || (head == NULL) || (length == NULL) || (port == 0U) ||
       (request->body == NULL) || (request->bodyLength == 0U) ||
       !wifi_isHttpResourcePath(request->resourcePath) || !wifi_isVisibleHttpText(request->condition) ||
       !wifi_isVisibleHttpText(host) || !wifi_isHttpBasePath(basePath))
    {
        return -EINVAL;
    }

    const int written = snprintf(head,
                                 capacity,
                                 "POST %s/%s HTTP/1.1\r\n"
                                 "Host: %s:%u\r\n"
                                 "Content-Type: application/fhir+json\r\n"
                                 "Accept: application/fhir+json\r\n"
                                 "Prefer: return=representation\r\n"
                                 "If-None-Exist: %s\r\n"
                                 "Content-Length: %zu\r\n\r\n",
                                 basePath,
                                 request->resourcePath,
                                 host,
                                 (unsigned int)port,
                                 request->condition,
                                 request->bodyLength);
    if((written < 0) || ((size_t)written >= capacity))
    {
        if(capacity > 0U)
        {
            head[0] = '\0';
        }
        return -ENOSPC;
    }

    *length = (size_t)written;
    return 0;
}

void wifi_beginHttpResponse(struct wifi_http_reader *reader, struct wifi_http_response *response)
{
    (void)memset(reader, 0, sizeof(*reader));
    (void)memset(response, 0, sizeof(*response));
    http_parser_init(&reader->parser, HTTP_RESPONSE);
    reader->parser.data = reader;
    reader->response = response;
}

int wifi_readHttpResponse(struct wifi_http_reader *reader, const uint8_t *data, size_t length, size_t *consumed)
{
    *consumed = 0U;
    if(reader->isComplete || (reader->failure != 0))
    {
        return -EBADMSG;
    }

    *consumed = http_parser_execute(&reader->parser, &wifi_HttpSettings, (const char *)data, length);
    if(reader->failure != 0)
    {
        return reader->failure;
    }
    if(reader->isComplete)
    {
        if(*consumed < length)
        {
            reader->response->keepsConnection = false;
        }
        return 0;
    }
    if(HTTP_PARSER_ERRNO(&reader->parser) != HPE_OK)
    {
        reader->failure = -EBADMSG;
        return -EBADMSG;
    }
    return -EAGAIN;
}

int wifi_finishHttpResponse(struct wifi_http_reader *reader)
{
    reader->response->keepsConnection = false;
    if(reader->isComplete)
    {
        return 0;
    }
    if(reader->failure != 0)
    {
        return -EBADMSG;
    }

    (void)http_parser_execute(&reader->parser, &wifi_HttpSettings, NULL, 0U);
    if(reader->isComplete)
    {
        return 0;
    }

    reader->failure = -EBADMSG;
    return -EBADMSG;
}

/** @} */
