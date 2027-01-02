#include "pilot_microphone.h"

#include "pilot_clear.h"

#include <stddef.h>
#include <string.h>

#define MICROPHONE_INPUT_FRAMES  128U
#define MICROPHONE_OUTPUT_FRAMES 64U
#define MICROPHONE_CENTER_TAP    47U
#define MICROPHONE_HISTORY_SIZE  (2U * MICROPHONE_CENTER_TAP)
#define MICROPHONE_OUTPUT_SCALE  INT64_C(67108864)
#define MICROPHONE_ROUNDING      (MICROPHONE_OUTPUT_SCALE / 2)

/* Symmetric Q30 low-pass, edge to center. The integer taps sum to exactly 2^30. */
/* clang-format off */
static const int32_t microphone_Coefficients[MICROPHONE_CENTER_TAP + 1U] = {
         6003,    -11404,    -36383,     -9869,     68090,     63035,
       -91711,   -170316,     62414,    324602,     76100,   -480576,
      -374946,    542967,    846359,   -374000,  -1425075,   -173219,
      1939322,   1195007,  -2109656,  -2661836,   1590676,   4349160,
       -60567,  -5802444,  -2652266,   6362161,   6432360,  -5261921,
    -10767200,   1792186,  14699323,   4501540, -16856743, -13635392,
     15537666,  25074033,  -8748308, -37732243,  -6100981,  50109506,
     33919452, -60540472, -91540564,  67510061, 334023965, 466926032,
};
/* clang-format on */

static int32_t microphone_Samples[MICROPHONE_HISTORY_SIZE + MICROPHONE_INPUT_FRAMES];

_Static_assert(MICROPHONE_INPUT_FRAMES >= MICROPHONE_HISTORY_SIZE,
               "One block replaces the entire FIR history");

static int32_t microphone_unpackSample(int32_t sample)
{
    /* Bias before the unsigned shift to discard the four unused bits and eight undriven bits. */
    const uint32_t biased = (((uint32_t)sample ^ UINT32_C(0x80000000)) >> 12);
    return ((int32_t)biased - 524288);
}

static int32_t microphone_filterSample(const int32_t *window)
{
    int64_t accumulator = ((int64_t)microphone_Coefficients[MICROPHONE_CENTER_TAP] * window[MICROPHONE_CENTER_TAP]);

    for(size_t index = 0U; index < MICROPHONE_CENTER_TAP; ++index)
    {
        const int32_t pair = (window[index] + window[MICROPHONE_HISTORY_SIZE - index]);
        accumulator += ((int64_t)microphone_Coefficients[index] * pair);
    }

    /* Convert 20-bit input times Q30 to 24-bit units, rounding ties away from zero. */
    const int64_t rounding = (accumulator < 0) ? -MICROPHONE_ROUNDING : MICROPHONE_ROUNDING;
    int64_t sample = ((accumulator + rounding) / MICROPHONE_OUTPUT_SCALE);

    if(sample > 8388607)
    {
        sample = 8388607;
    }
    else if(sample < -8388608)
    {
        sample = -8388608;
    }
    else
    {
        /* The FIR can overshoot at a full-scale transition. */
    }

    return ((int32_t)sample * 256);
}

void pilot_microphone_reset(void)
{
    pilot_clearSamples(microphone_Samples, sizeof(microphone_Samples));
}

void pilot_microphone_decimate(const int32_t stereo[256], int32_t mono[64])
{
    for(size_t frame = 0U; frame < MICROPHONE_INPUT_FRAMES; ++frame)
    {
        microphone_Samples[MICROPHONE_HISTORY_SIZE + frame] = microphone_unpackSample(stereo[2U * frame]);
    }

    for(size_t frame = 0U; frame < MICROPHONE_OUTPUT_FRAMES; ++frame)
    {
        mono[frame] = microphone_filterSample(&microphone_Samples[(2U * frame) + 1U]);
    }

    (void)memmove(microphone_Samples, &microphone_Samples[MICROPHONE_INPUT_FRAMES], MICROPHONE_HISTORY_SIZE * sizeof(int32_t));
    pilot_clearSamples(&microphone_Samples[MICROPHONE_HISTORY_SIZE], MICROPHONE_INPUT_FRAMES * sizeof(int32_t));
}

void pilot_microphone_advance_history(const int32_t stereo[256])
{
    /* Only the newest frames contribute to a later block. The working area stays clear. */
    for(size_t index = 0U; index < MICROPHONE_HISTORY_SIZE; ++index)
    {
        const size_t frame = MICROPHONE_INPUT_FRAMES - MICROPHONE_HISTORY_SIZE + index;
        microphone_Samples[index] = microphone_unpackSample(stereo[2U * frame]);
    }
}
