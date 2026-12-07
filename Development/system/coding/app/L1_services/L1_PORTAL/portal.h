/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_PORTAL PORTAL
 * @{
 * @file
 * Adapter over the Zephyr HTTP server for the Wi-Fi setup page.
 */

#ifndef L1_PORTAL_H
#define L1_PORTAL_H

#include <stddef.h>

#include <zephyr/kernel.h>

#include "wifi.h"

/** Status shown on the page. */
enum portal_status
{
    PORTAL_STATUS_SCANNING,       /**< Scan in progress; the list is not ready. */
    PORTAL_STATUS_SELECTING,      /**< List ready; waiting for the user. */
    PORTAL_STATUS_CONNECTING,     /**< Connect request in progress. */
    PORTAL_STATUS_CONNECT_FAILED, /**< Last connect failed; the page shows the cause. */
    PORTAL_STATUS_CONNECTED,      /**< Connected and network saved. */
    PORTAL_STATUS_SAVE_FAILED,    /**< Connected, but the network could not be saved. */
    PORTAL_STATUS_CLOSING,        /**< Setup ends on every closure, including success and Start. */
};

/** Kind of request from the page. */
enum portal_request_type
{
    PORTAL_REQUEST_CONNECT,  /**< Join the network in portal_request.network. */
    PORTAL_REQUEST_RESCAN,   /**< Scan again and publish the new list. */
    PORTAL_REQUEST_CANCEL,   /**< End setup. */
    PORTAL_REQUEST_ACTIVITY, /**< The user selected a network or typed. */
};

/** Request from the page. */
struct portal_request
{
    enum portal_request_type type; /**< Kind of request. */
    struct wifi_network network;   /**< Network to join, for PORTAL_REQUEST_CONNECT only. */
};

/** Start the HTTP server on WIFI_HOTSPOT_ADDRESS; call after wifi_startHotspot(). */
int portal_start(void);

/** Stop the HTTP server within 1 s and erase all pending requests and form data. */
int portal_stop(void);

/** Publish the scanned network list shown on the page. */
void portal_setNetworks(const struct wifi_scan_entry *list, size_t count);

/** Publish the portal status and optional error cause shown on the page. */
void portal_setStatus(enum portal_status status, int error);

/** Publish the station IPv4 address shown after a successful join, or "". */
void portal_setAddress(const char *address);

/** Wait for the next user request from the page; returns 0 or -EAGAIN. Clear password after use. */
int portal_waitForRequest(struct portal_request *request, k_timeout_t timeout);

#endif /* L1_PORTAL_H */

/** @} */
