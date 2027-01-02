#include "access.h"
#include <zephyr/random/random.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#undef assert
#define assert(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
        exit(1); \
    } \
} while (0)

static bool failed;
static unsigned offset;

int sys_csrand_get(void *destination, size_t length)
{
    assert(length == ACCESS_KEY_LENGTH);
    for (unsigned index = 0; index < length; ++index) {
        ((uint8_t *)destination)[index] = (uint8_t)(offset + index);
    }
    return failed ? -EIO : 0;
}

static void check_empty(const void *value, size_t size)
{
    const uint8_t *bytes = value;
    for (size_t index = 0; index < size; ++index) {
        assert(bytes[index] == 0);
    }
}

int main(void)
{
    uint8_t key[ACCESS_KEY_LENGTH + 1U];
    char visible[ACCESS_KEY_LENGTH + 1U];
    const char *alphabet = "ABCDEFGHJKLNPQRSTUVXYZ0123456789";
    assert(strlen(alphabet) == 32);
    assert(!access_read(visible));
    for (offset = 0; offset < 256; ++offset) {
        assert(access_prepare(key) == 0);
        assert(access_read(visible));
        assert(strlen(visible) == ACCESS_KEY_LENGTH);
        assert(!memcmp(key, visible, sizeof(key)));
        for (unsigned index = 0; index < ACCESS_KEY_LENGTH; ++index) {
            assert(visible[index] == alphabet[(offset + index) % 32U]);
        }
        access_forget(key, sizeof(key));
        check_empty(key, sizeof(key));
        assert(access_read(visible));
        access_clear();
        assert(!access_read(visible));
        check_empty(visible, sizeof(visible));
    }
    assert(access_prepare(key) == 0);
    failed = true;
    assert(access_prepare(key) != 0 && !access_read(visible));
    check_empty(key, sizeof(key));
    check_empty(visible, sizeof(visible));
    puts("PASS 256 deterministic byte patterns, erasure, failure without key reuse");
    return 0;
}
