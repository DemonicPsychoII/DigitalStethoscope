/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/* Host harness for L1_FILTER.
 *
 *   band <murmur|bpm> <blockSize>       reads one sample per line from stdin, runs the band filter
 *                                       in blocks of blockSize and prints one output per line
 *   inplace <murmur|bpm> <blockSize>    as band, but the output overwrites the input array
 *   clear <murmur|bpm> <blockSize>      runs the input, clears the filter, runs it again;
 *                                       prints the second run
 *   envelope <blockSize>                as band, through the two-stage envelope low-pass
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "filter.h"

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define HARNESS_MAXIMUM_SAMPLES 200000U
#define HARNESS_MAXIMUM_BLOCK   1024U

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL VARIABLES                                                     */
/***********************************************************************/

static float harness_Input[HARNESS_MAXIMUM_SAMPLES];
static float harness_Output[HARNESS_MAXIMUM_SAMPLES];

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

static size_t harness_readSamples(void);
static enum filter_kind harness_kind(const char *name);
static void harness_runBand(struct filter_instance *instance, size_t count, size_t blockSize, bool isInPlace);
static void harness_runEnvelope(size_t count, size_t blockSize);

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

int main(int argumentCount, char **arguments)
{
    int status = 2;

    if(argumentCount >= 3)
    {
        const char *operation = arguments[1];
        const size_t blockSize = (size_t)strtoul(arguments[argumentCount - 1], NULL, 10);
        const size_t count = harness_readSamples();
        struct filter_instance instance;

        if((blockSize > 0U) && (blockSize <= HARNESS_MAXIMUM_BLOCK))
        {
            status = 0;

            if((strcmp(operation, "band") == 0) && (argumentCount == 4))
            {
                filter_initialize(&instance, harness_kind(arguments[2]));
                harness_runBand(&instance, count, blockSize, false);
            }
            else if((strcmp(operation, "inplace") == 0) && (argumentCount == 4))
            {
                filter_initialize(&instance, harness_kind(arguments[2]));
                harness_runBand(&instance, count, blockSize, true);
            }
            else if((strcmp(operation, "clear") == 0) && (argumentCount == 4))
            {
                filter_initialize(&instance, harness_kind(arguments[2]));
                harness_runBand(&instance, count, blockSize, false);
                filter_clear(&instance);
                harness_runBand(&instance, count, blockSize, false);
            }
            else if((strcmp(operation, "envelope") == 0) && (argumentCount == 3))
            {
                harness_runEnvelope(count, blockSize);
            }
            else
            {
                status = 2;
            }
        }

        for(size_t sample = 0U; (status == 0) && (sample < count); sample++)
        {
            printf("%.9g\n", (double)harness_Output[sample]);
        }
    }

    if(status != 0)
    {
        fprintf(stderr, "usage: band|inplace|clear <murmur|bpm> <blockSize> | envelope <blockSize>\n");
    }

    return status;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static size_t harness_readSamples(void)
{
    size_t count = 0U;
    float value = 0.0f;

    while((count < HARNESS_MAXIMUM_SAMPLES) && (scanf("%f", &value) == 1))
    {
        harness_Input[count] = value;
        count++;
    }

    return count;
}

static enum filter_kind harness_kind(const char *name)
{
    return (strcmp(name, "murmur") == 0) ? FILTER_KIND_MURMUR : FILTER_KIND_BPM;
}

static void harness_runBand(struct filter_instance *instance, size_t count, size_t blockSize, bool isInPlace)
{
    for(size_t first = 0U; first < count; first += blockSize)
    {
        const size_t size = ((count - first) < blockSize) ? (count - first) : blockSize;

        if(isInPlace)
        {
            float block[HARNESS_MAXIMUM_BLOCK];

            memcpy(block, &harness_Input[first], size * sizeof(float));
            filter_processBlock(instance, block, block, size);
            memcpy(&harness_Output[first], block, size * sizeof(float));
        }
        else
        {
            filter_processBlock(instance, &harness_Input[first], &harness_Output[first], size);
        }
    }
}

static void harness_runEnvelope(size_t count, size_t blockSize)
{
    struct filter_envelope envelope;

    filter_clearEnvelope(&envelope);

    for(size_t first = 0U; first < count; first += blockSize)
    {
        const size_t size = ((count - first) < blockSize) ? (count - first) : blockSize;

        filter_smoothEnvelope(&envelope, &harness_Input[first], &harness_Output[first], size);
    }
}
