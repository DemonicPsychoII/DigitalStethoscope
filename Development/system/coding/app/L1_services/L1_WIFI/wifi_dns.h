/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_WIFI
 * @{
 * @file
 * Cancellable IPv4 lookup shared by L1_WIFI workers. Private to L1_WIFI.
 */

#ifndef L1_WIFI_DNS_H
#define L1_WIFI_DNS_H

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>
#include <zephyr/net/net_ip.h>

/** One IPv4 lookup of an owning worker; also the resolver's callback context. */
struct wifi_dns_lookup
{
    /* Set once by the owner. */
    struct k_mutex *lock;                   /**< Owner's state lock; protects the fields below it. */
    struct k_event *events;                 /**< Owner's event object. */
    uint32_t resolvedEvent;                 /**< Bit posted when the resolver delivered its terminal status. */
    bool (*isCurrent)(uint32_t generation); /**< Owner's check that the operation is still pending; called with lock held. */

    /* Per lookup, protected by lock. */
    uint32_t generation;            /**< Operation that submitted the query. */
    bool addressIsValid;            /**< address holds the first usable IPv4 result. */
    struct net_sockaddr_in address; /**< Owned copy of the first IPv4 result. */
    bool isComplete;                /**< The resolver delivered its terminal status. */
    int result;                     /**< 0 with a usable address, or a negative error code. */

    /* Used by the owner's worker only. */
    const char *host;    /**< Name of the submitted query; needed to cancel it. */
    uint16_t identifier; /**< Resolver identifier of the submitted query. */
    bool isSubmitted;    /**< The resolver may still hold the query. */
};

/** Resolve @p host to its first IPv4 address with cancellation polling; release with wifi_releaseLookup(). */
int wifi_resolveIpv4(struct wifi_dns_lookup *lookup,
                     const char *host,
                     uint32_t generation,
                     k_timepoint_t deadline,
                     int32_t resolverTimeoutMilliseconds,
                     int32_t pollIntervalMilliseconds,
                     struct net_sockaddr_in *address);

/** Cancel any submitted query so no resolver callback can run afterwards. */
int wifi_releaseLookup(struct wifi_dns_lookup *lookup);

#endif /* L1_WIFI_DNS_H */

/** @} */
