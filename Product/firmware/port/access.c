#include "access.h"

#include <errno.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/random/random.h>

static struct k_spinlock guard;
static uint8_t current_key[ACCESS_KEY_LENGTH + 1U];

void access_forget(void *bytes, unsigned size)
{
    volatile uint8_t *cursor = bytes;
    while (size) {
        *cursor++ = 0;
        --size;
    }
}

void access_clear(void)
{
    k_spinlock_key_t lock = k_spin_lock(&guard);
    access_forget(current_key, sizeof(current_key));
    k_spin_unlock(&guard, lock);
}

int access_prepare(uint8_t key[ACCESS_KEY_LENGTH + 1U])
{
    static const char alphabet[] = "ABCDEFGHJKLNPQRSTUVXYZ0123456789";
    _Static_assert(sizeof(alphabet) == 33U, "One symbol carries five random bits");
    access_clear();
    if (sys_csrand_get(key, ACCESS_KEY_LENGTH) != 0) {
        access_forget(key, ACCESS_KEY_LENGTH + 1U);
        return -EIO;
    }
    for (unsigned index = 0; index < ACCESS_KEY_LENGTH; ++index) {
        key[index] = (uint8_t)alphabet[key[index] & 31U];
    }
    key[ACCESS_KEY_LENGTH] = 0;
    k_spinlock_key_t lock = k_spin_lock(&guard);
    memcpy(current_key, key, sizeof(current_key));
    k_spin_unlock(&guard, lock);
    return 0;
}

bool access_read(char key[ACCESS_KEY_LENGTH + 1U])
{
    k_spinlock_key_t lock = k_spin_lock(&guard);
    memcpy(key, current_key, sizeof(current_key));
    k_spin_unlock(&guard, lock);
    return key[0] != 0;
}
