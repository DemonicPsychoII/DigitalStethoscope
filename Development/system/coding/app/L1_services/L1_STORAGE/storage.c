/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_STORAGE
 * @{
 * @file
 * Implementation of the L1_STORAGE module.
 */

#include "storage.h"

#include <errno.h>
#include <stdbool.h>
#include <string.h>

#include <zephyr/logging/log.h>
#include <zephyr/settings/settings.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/crc.h>

#define STORAGE_SERVER_PROFILE_MAGIC            "STPV"
#define STORAGE_SERVER_PROFILE_MAGIC_LENGTH     (4U)
#define STORAGE_SERVER_PROFILE_VERSION          (1U)
#define STORAGE_FLASH_SIZE                      (0x1000000U)
#define STORAGE_SERVER_PROFILE_PARTITION_OFFSET (0xF00000U)

#define STORAGE_SERVER_PROFILE_MAX_SIZE                                                                 \
    (STORAGE_SERVER_PROFILE_MAGIC_LENGTH + 1 + 2 + STORAGE_SERVER_PROFILE_BASE_URL_MAX_LENGTH + 4 + 2 + \
     STORAGE_SERVER_PROFILE_CERTIFICATE_MAX_LENGTH + 4)

BUILD_ASSERT(STORAGE_SERVER_PROFILE_MAX_SIZE <= PARTITION_SIZE(server_profile_partition), "The largest server profile image must fit its partition");
BUILD_ASSERT((PARTITION_OFFSET(storage_partition) + PARTITION_SIZE(storage_partition)) <= PARTITION_OFFSET(server_profile_partition), "Settings must end before the server profile partition starts");
BUILD_ASSERT(PARTITION_OFFSET(server_profile_partition) == STORAGE_SERVER_PROFILE_PARTITION_OFFSET, "The server profile partition must keep its fixed start");
BUILD_ASSERT((PARTITION_OFFSET(server_profile_partition) + PARTITION_SIZE(server_profile_partition)) <= STORAGE_FLASH_SIZE, "The server profile partition must end within the flash");

struct storage_read_context
{
    void *data;
    size_t size;
    int result;
};

struct storage_image_reader
{
    const struct flash_area *area;
    off_t offset;
    uint32_t checksum;
};

LOG_MODULE_REGISTER(storage, LOG_LEVEL_INF);

static int storage_loadRecord(const char *key, size_t length, settings_read_cb read, void *readArgument, void *parameter)
{
    struct storage_read_context *context = parameter;

    /* The subtree is the full name, so the record itself has no key left; entries below it are other records. */
    if(key != NULL)
    {
        return 0;
    }
    if(length == 0U)
    {
        context->result = -ENOENT;
        return 0;
    }
    if(length != context->size)
    {
        context->result = -EINVAL;
        return 0;
    }

    const ssize_t readLength = read(readArgument, context->data, context->size);
    context->result = (readLength == (ssize_t)context->size) ? 0 : -EIO;
    return 0;
}

static int storage_readImage(struct storage_image_reader *reader, void *data, size_t size)
{
    const int result = flash_area_read(reader->area, reader->offset, data, size);
    if(result != 0)
    {
        return result;
    }

    reader->offset += (off_t)size;
    reader->checksum = crc32_ieee_update(reader->checksum, data, size);
    return 0;
}

static int storage_readLength(struct storage_image_reader *reader, uint16_t maximumLength, uint16_t *length)
{
    uint8_t lengthBytes[2] = {0};
    const int result = storage_readImage(reader, lengthBytes, sizeof(lengthBytes));
    if(result != 0)
    {
        return result;
    }

    *length = sys_get_le16(lengthBytes);
    if((*length == 0U) || (*length > maximumLength))
    {
        return -EBADMSG;
    }

    return 0;
}

static int storage_parseServerProfile(struct storage_image_reader *reader, struct storage_server_profile *serverProfile)
{
    static const uint8_t erasedMagic[STORAGE_SERVER_PROFILE_MAGIC_LENGTH] = {0xFFU, 0xFFU, 0xFFU, 0xFFU};
    uint8_t magic[STORAGE_SERVER_PROFILE_MAGIC_LENGTH] = {0};
    uint8_t version = 0U;
    uint8_t keepAliveBytes[4] = {0};
    uint8_t checksumBytes[4] = {0};
    uint16_t baseUrlLength = 0U;
    uint16_t certificateLength = 0U;

    int result = storage_readImage(reader, magic, sizeof(magic));
    if(result != 0)
    {
        return result;
    }
    if(memcmp(magic, erasedMagic, sizeof(magic)) == 0)
    {
        return -ENOENT;
    }
    if(memcmp(magic, STORAGE_SERVER_PROFILE_MAGIC, sizeof(magic)) != 0)
    {
        return -EBADMSG;
    }

    result = storage_readImage(reader, &version, sizeof(version));
    if(result != 0)
    {
        return result;
    }
    if(version != STORAGE_SERVER_PROFILE_VERSION)
    {
        return -EBADMSG;
    }

    result = storage_readLength(reader, STORAGE_SERVER_PROFILE_BASE_URL_MAX_LENGTH, &baseUrlLength);
    if(result != 0)
    {
        return result;
    }
    result = storage_readImage(reader, serverProfile->baseUrl, baseUrlLength);
    if(result != 0)
    {
        return result;
    }
    serverProfile->baseUrl[baseUrlLength] = '\0';

    result = storage_readImage(reader, keepAliveBytes, sizeof(keepAliveBytes));
    if(result != 0)
    {
        return result;
    }
    serverProfile->serverKeepAliveSeconds = sys_get_le32(keepAliveBytes);

    result = storage_readLength(reader, STORAGE_SERVER_PROFILE_CERTIFICATE_MAX_LENGTH, &certificateLength);
    if(result != 0)
    {
        return result;
    }
    result = storage_readImage(reader, serverProfile->certificate, certificateLength);
    if(result != 0)
    {
        return result;
    }
    serverProfile->certificate[certificateLength] = '\0';

    const uint32_t calculatedChecksum = reader->checksum;
    result = storage_readImage(reader, checksumBytes, sizeof(checksumBytes));
    if(result != 0)
    {
        return result;
    }
    if(sys_get_le32(checksumBytes) != calculatedChecksum)
    {
        return -EBADMSG;
    }

    /* Text fields are used as C strings, so an embedded NUL would shorten them silently. */
    if((memchr(serverProfile->baseUrl, '\0', baseUrlLength) != NULL) || (memchr(serverProfile->certificate, '\0', certificateLength) != NULL))
    {
        return -EBADMSG;
    }

    serverProfile->certificateLength = certificateLength;
    return 0;
}

int storage_init(void)
{
    const int result = settings_subsys_init();
    if(result != 0)
    {
        LOG_ERR("Settings init failed (%d)", result);
    }
    return result;
}

int storage_read(const char *name, void *data, size_t size)
{
    struct storage_read_context context = {.data = data, .size = size, .result = -ENOENT};
    const int result = settings_load_subtree_direct(name, storage_loadRecord, &context);
    return (result == 0) ? context.result : result;
}

int storage_write(const char *name, const void *data, size_t size)
{
    /* A zero-length save makes the settings backend delete the record and report success. */
    if((data == NULL) || (size == 0U))
    {
        return -EINVAL;
    }
    return settings_save_one(name, data, size);
}

int storage_readServerProfile(struct storage_server_profile *serverProfile)
{
    if(serverProfile == NULL)
    {
        return -EINVAL;
    }

    struct storage_image_reader reader = {.area = NULL, .offset = 0, .checksum = 0U};
    int result = flash_area_open(PARTITION_ID(server_profile_partition), &reader.area);
    if(result == 0)
    {
        result = storage_parseServerProfile(&reader, serverProfile);
        flash_area_close(reader.area);
    }

    if(result != 0)
    {
        (void)memset(serverProfile, 0, sizeof(*serverProfile));
    }

    return result;
}

/** @} */
