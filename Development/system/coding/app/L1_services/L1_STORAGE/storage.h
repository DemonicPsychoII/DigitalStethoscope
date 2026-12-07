/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_STORAGE STORAGE
 * @{
 * @file
 * Adapter over the Zephyr settings subsystem and read-only server profile partition (P28).
 */

#ifndef L1_STORAGE_H
#define L1_STORAGE_H

#include <stddef.h>
#include <stdint.h>

#define STORAGE_SERVER_PROFILE_BASE_URL_MAX_LENGTH    (256)  /**< P28-LIMITS: longest canonical base URL in bytes. */
#define STORAGE_SERVER_PROFILE_CERTIFICATE_MAX_LENGTH (8192) /**< P28-LIMITS: longest PEM certificate in bytes. */

/** Contents of a valid server profile image, format version 1. */
struct storage_server_profile
{
    char baseUrl[STORAGE_SERVER_PROFILE_BASE_URL_MAX_LENGTH + 1];        /**< Canonical HTTPS FHIR base URL, NUL-terminated. */
    uint32_t serverKeepAliveSeconds;                                     /**< Server idle connection timeout. */
    char certificate[STORAGE_SERVER_PROFILE_CERTIFICATE_MAX_LENGTH + 1]; /**< PEM public server certificate, NUL-terminated. */
    size_t certificateLength;                                            /**< Certificate length in bytes, without the terminating NUL. */
};

/** @brief Initialize the settings subsystem and its flash backend. Call once before other functions. */
int storage_init(void);

/** @brief Read a named record of exact @p size bytes from flash. Returns 0, -ENOENT, -EINVAL, or error. */
int storage_read(const char *name, void *data, size_t size);

/** @brief Atomically write a named record of @p size bytes to flash. Returns 0 or a negative error code. */
int storage_write(const char *name, const void *data, size_t size);

/** @brief Read and validate the server profile image (cleared on failure). Returns 0, -ENOENT, -EBADMSG, -EINVAL, or flash error. */
int storage_readServerProfile(struct storage_server_profile *serverProfile);

#endif /* L1_STORAGE_H */

/** @} */
