#ifndef PILOT_ACCESS_H
#define PILOT_ACCESS_H

#include <stdbool.h>
#include <stdint.h>

#define ACCESS_KEY_LENGTH 12U

enum access_state {
    ACCESS_INITIALIZING,
    ACCESS_UNAVAILABLE,
    ACCESS_NO_NETWORK,
    ACCESS_NO_PROFILE,
    ACCESS_REGISTERING,
    ACCESS_VERIFYING,
    ACCESS_READY
};

/** Take a locked snapshot of the delivery prerequisites published by L2_COMMUNICATION. */
enum access_state access_state_get(void);

int access_prepare(uint8_t key[ACCESS_KEY_LENGTH + 1U]);
bool access_read(char key[ACCESS_KEY_LENGTH + 1U]);
void access_clear(void);
void access_forget(void *bytes, unsigned size);
#endif
