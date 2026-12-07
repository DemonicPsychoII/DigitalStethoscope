/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_WIFI WIFI
 * @{
 * @file
 * Adapter over the Zephyr Wi-Fi driver: station, setup hotspot with DHCP,
 * SNTP time synchronization and TLS 1.3 server connection.
 */

#ifndef L1_WIFI_H
#define L1_WIFI_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/kernel.h>
#include <zephyr/net/wifi.h>

#define WIFI_HOTSPOT_ADDRESS        "192.168.4.1"                   /**< Device address in the setup hotspot. */
#define WIFI_SCAN_LIST_SIZE         (16)                            /**< Strongest distinct networks kept per scan. */
#define WIFI_ADDRESS_SIZE           (sizeof("255.255.255.255"))     /**< Text of an IPv4 address with terminator. */
#define WIFI_DEVICE_IDENTIFIER_SIZE (sizeof("stetho-AABBCCDDEEFF")) /**< Physical identifier with terminator. */
#define WIFI_HTTP_BODY_CAPACITY     (4096U)                         /**< Response body bytes kept. */
#define WIFI_HTTP_LOCATION_SIZE     (512U)                          /**< Longest Location value with terminator. */

/** One conditional POST to the configured server; fields are borrowed until completion. */
struct wifi_http_request
{
    const char *resourcePath; /**< Resource type relative to the base path, e.g. "Device". */
    const char *condition;    /**< If-None-Exist value. */
    const char *body;         /**< Frozen JSON body; not terminated. */
    size_t bodyLength;        /**< Bytes in body. */
};

/** One received response. Valid once its exchange completed with 0. */
struct wifi_http_response
{
    uint16_t status;                        /**< HTTP status code. */
    bool hasLocation;                       /**< A Location header was present. */
    char location[WIFI_HTTP_LOCATION_SIZE]; /**< Location value, NUL-terminated; "" when absent. */
    char body[WIFI_HTTP_BODY_CAPACITY];     /**< Decoded body, not terminated; chunked framing removed. */
    size_t bodyLength;                      /**< Bytes in body. */
    bool bodyHasOverflowed;                 /**< True if body exceeded WIFI_HTTP_BODY_CAPACITY. */
    bool keepsConnection;                   /**< True if the connection may carry the next request. */
};

/** Network name and password, as entered on the setup page. */
struct wifi_network
{
    char name[WIFI_SSID_MAX_LEN + 1];    /**< Network name, 1 to 32 characters. */
    char password[WIFI_PSK_MAX_LEN + 1]; /**< Password, 8 to 64 characters, or "" if open. */
};

/** One network returned by wifi_waitForScanResult(). */
struct wifi_scan_entry
{
    char name[WIFI_SSID_MAX_LEN + 1]; /**< Network name. */
    bool needsPassword;               /**< True if the network needs a password. */
};

/** A normalized time. */
struct normalised_time
{
    uint64_t utc_seconds;
    uint32_t utc_fraction_nanoseconds; /**< Range: 0–999,999,999. */
    uint64_t receive_monotonic_microseconds;
    uint32_t estimated_uncertainty_microseconds;
};

/** UTC and monotonic time paired when synchronization is applied. */
struct applied_time_anchor
{
    uint64_t utc_seconds;
    uint32_t utc_fraction_nanoseconds; /**< Range: 0–999,999,999. */
    uint64_t applied_monotonic_microseconds;
    uint32_t estimated_uncertainty_microseconds;
};

/** Bounded cause of a failed secure connection; carries no secrets or patient context. */
enum wifi_secure_connection_cause
{
    WIFI_SECURE_CONNECTION_CAUSE_NONE,          /**< Connected and verified. */
    WIFI_SECURE_CONNECTION_CAUSE_CONFIGURATION, /**< Endpoint or certificate unusable on this device. */
    WIFI_SECURE_CONNECTION_CAUSE_RESOLUTION,    /**< Server name not resolved to IPv4. */
    WIFI_SECURE_CONNECTION_CAUSE_TCP,           /**< TCP connection refused, reset or unreachable. */
    WIFI_SECURE_CONNECTION_CAUSE_TIMEOUT,       /**< Deadline reached before verification. */
    WIFI_SECURE_CONNECTION_CAUSE_TLS,           /**< Handshake failed, including no TLS 1.3 or client cert required. */
    WIFI_SECURE_CONNECTION_CAUSE_TRUST,         /**< Certificate, name or validity rejected. */
    WIFI_SECURE_CONNECTION_CAUSE_CANCELLED,     /**< Cancelled before completion. */
};

/** The one configured server, validated at boot. */
struct wifi_secure_server
{
    int64_t validFromUtcSeconds;  /**< Start of the trusted certificate's validity. */
    int64_t validUntilUtcSeconds; /**< End of the trusted certificate's validity. */
};

/** Initialize the Wi-Fi module, callbacks and work queues. Call once before other functions. */
int wifi_init(void);

/** Return true if network name and password lengths fit Wi-Fi limits (empty password = open). */
bool wifi_isValidNetwork(const struct wifi_network *network);

/** Drain any old disconnect and send a station connect request; wait with wifi_waitForConnection(). */
int wifi_connect(const struct wifi_network *network);

/** Wait for connect result and IPv4 address; returns 0 online, -EAGAIN pending, or failure cause. */
int wifi_waitForConnection(k_timeout_t timeout);

/** Disconnect the station and cancel any pending connect request. */
int wifi_disconnect(void);

/** Return true if the station is connected with an IPv4 address. */
bool wifi_isConnected(void);

/** Write the station IPv4 address as text ("" on error); returns 0, -ENOTCONN, -EINVAL or -ENOSPC. */
int wifi_getAddress(char *text, size_t size);

/** Write "stetho-" plus the factory eFuse MAC as uppercase hex; returns 0, -EINVAL, -EIO or -ENODATA. */
int wifi_getDeviceIdentifier(char *identifier, size_t size);

/** Start a network scan asynchronously; collect results with wifi_waitForScanResult(). */
int wifi_startScan(void);

/** Cancel a running scan and wait for the driver to finish it. */
int wifi_cancelScan(void);

/** Wait for scan completion and copy found networks; returns count, -EAGAIN or negative error. */
int wifi_waitForScanResult(struct wifi_scan_entry *list, size_t listSize, k_timeout_t timeout);

/** Open the unencrypted setup hotspot named "Stetho-<MAC>" on WIFI_HOTSPOT_ADDRESS. */
int wifi_startHotspot(void);

/** Close the setup hotspot within the 1 s stop bound. */
int wifi_stopHotspot(void);

/** Start the hotspot DHCPv4 server; call after wifi_startHotspot(). */
int wifi_startDHCPServer(void);

/** Stop the hotspot DHCPv4 server within the 1 s stop bound. */
int wifi_stopDHCPServer(void);

/** Submit SNTP time synchronization asynchronously; @p ntpServer is borrowed until completion/cancel. */
int wifi_startTimeSynchronization(const char *ntpServer);

/** Wait for time synchronization; returns 0 with sample, -EAGAIN if pending, or terminal error. */
int wifi_waitForTimeSynchronization(struct normalised_time *time, k_timeout_t timeout);

/** Cancel pending time synchronization within the 1 s stop bound. */
int wifi_cancelTimeSynchronization(void);

/** Apply a normalized time sample to SYS_CLOCK_REALTIME and output the applied anchor. */
int wifi_applyTimeSynchronization(const struct normalised_time *time, struct applied_time_anchor *anchor);

/** Validate and register the server base URL and single PEM trust anchor once at boot. */
int wifi_configureSecureServer(const char *baseUrl, const char *certificate, size_t certificateLength, struct wifi_secure_server *server);

/** Submit one TLS 1.3 connection to the configured server without waiting. */
int wifi_startSecureConnection(k_timepoint_t deadline);

/** Wait for the secure connection; returns 0 when retained, -EAGAIN pending, or terminal error. */
int wifi_waitForSecureConnection(enum wifi_secure_connection_cause *cause, k_timeout_t timeout);

/** Cancel a pending secure connection or exchange within the 1 s stop bound. */
int wifi_cancelSecureConnection(void);

/** Close the retained secure connection; returns -EBUSY while an exchange is active. */
int wifi_closeSecureConnection(void);

/** Submit one conditional POST over the retained connection; request/response borrowed until completion. */
int wifi_startSecureExchange(const struct wifi_http_request *request, struct wifi_http_response *response, k_timepoint_t deadline);

/** Wait for the active exchange; returns 0 on complete response, -EAGAIN pending, or negative error. */
int wifi_waitForSecureExchange(k_timeout_t timeout);

#endif /* L1_WIFI_H */

/** @} */
