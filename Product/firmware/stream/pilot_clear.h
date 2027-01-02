#ifndef PILOT_CLEAR_H
#define PILOT_CLEAR_H

#include <stddef.h>

/** Volatile stores keep the compiler from removing the last write before release. */
static inline void pilot_clearSamples(void *storage, size_t bytes)
{
    volatile unsigned char *samples = storage;

    for(size_t index = 0U; index < bytes; ++index)
    {
        samples[index] = 0U;
    }
}

#endif
