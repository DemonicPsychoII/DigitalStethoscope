/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/* Host harness for L1_BPM. It includes bpm.c so that the stage E collection
 * can be fed with given decisions. Commands come from stdin, one per line:
 *
 *   begin                                      bpm_beginEnvelope and bpm_beginSession
 *   audio <blockSize> <sample>...              BPM filter and stage A in blocks; prints
 *                                              "count <startedCount>" per block and
 *                                              "value <index> <value>" per kept value and
 *                                              decides each update without clipped samples
 *   values <clipped> <silent> <value>...       writes envelope values through stage B; at each
 *                                              update count copies the window and decides it
 *   window <count> <clipped> <silent> <v>...   puts 800 values before <count> into the store,
 *                                              copies and decides that window
 *   copy <count> <extraWrites>                 writes values 0 .. count - 1 equal to their index,
 *                                              starts the copy of the window before count and,
 *                                              after its first value, writes the extraWrites
 *                                              values count .. count + extraWrites - 1; prints
 *                                              "copy <intact> <matches> <startedCount>"
 *   collect <bpm> | collect-rejected <reason>  adds a decision of the window <first> <last>
 *     followed by <first> <last>
 *   skip <count>                               bpm_addSkippedWindows
 *   finalize <sessionLengthSamples>            prints the session result
 *   state                                      prints the hold rule and stage E counts
 *   refine <shift> <before> <at> <after>       sets the correlation around shift; prints "period <p>"
 *   correlate <v0> ... <v799>                  correlates a window given after the log step;
 *                                              prints "correlation <c19> ... <c201>"
 *
 * Decisions print as
 *   decision <count> <accepted> <bpm> <strength> <reason> <first> <last> <heldShift>
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdint.h>

static void harness_afterWindowValueCopy(uint32_t value);

#define BPM_AFTER_WINDOW_VALUE_COPY(value) harness_afterWindowValueCopy(value)

#include "../../../L1_services/L1_BPM/bpm.c"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define HARNESS_MAXIMUM_LINE  (1U << 22)
#define HARNESS_MAXIMUM_BLOCK 1024U

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

static const char *const harness_ReasonNames[] = {
    "none",
    "no-repeat",
    "outside-range",
    "clipping",
    "no-microphone-signal",
    "weak-repeat",
    "analysis-late",
};

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL VARIABLES                                                     */
/***********************************************************************/

static char harness_Line[HARNESS_MAXIMUM_LINE];
static struct bpm_envelope harness_Envelope;
static struct bpm_envelope_store harness_Store;
static struct bpm_estimator harness_Estimator;
static struct filter_instance harness_Filter;
static uint32_t harness_WritesDuringCopy;

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

static enum bpm_reason harness_reason(const char *name);
static void harness_printDecision(uint32_t count, const struct bpm_window_decision *decision);
static void harness_decide(uint32_t count, const struct bpm_clipping_and_silence_counts *counts);
static void harness_writeValue(float value);
static void harness_afterWindowValueCopy(uint32_t value);
static void harness_audio(char *arguments);
static void harness_values(char *arguments);
static void harness_window(char *arguments);
static void harness_copy(char *arguments);
static void harness_collect(char *arguments, bool isAccepted);
static void harness_finalize(char *arguments);
static void harness_refine(char *arguments);
static void harness_correlate(char *arguments);
static void harness_state(void);

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

int main(void)
{
    filter_initialize(&harness_Filter, FILTER_KIND_BPM);
    bpm_beginEnvelope(&harness_Envelope, &harness_Store);
    bpm_beginSession(&harness_Estimator);

    int status = 0;

    while((status == 0) && (fgets(harness_Line, (int)sizeof(harness_Line), stdin) != NULL))
    {
        char command[32] = {0};
        int consumed = 0;

        if(sscanf(harness_Line, "%31s%n", command, &consumed) == 1)
        {
            char *arguments = &harness_Line[consumed];

            if(strcmp(command, "begin") == 0)
            {
                bpm_beginEnvelope(&harness_Envelope, &harness_Store);
                bpm_beginSession(&harness_Estimator);
            }
            else if(strcmp(command, "audio") == 0)
            {
                harness_audio(arguments);
            }
            else if(strcmp(command, "values") == 0)
            {
                harness_values(arguments);
            }
            else if(strcmp(command, "window") == 0)
            {
                harness_window(arguments);
            }
            else if(strcmp(command, "copy") == 0)
            {
                harness_copy(arguments);
            }
            else if(strcmp(command, "collect") == 0)
            {
                harness_collect(arguments, true);
            }
            else if(strcmp(command, "collect-rejected") == 0)
            {
                harness_collect(arguments, false);
            }
            else if(strcmp(command, "skip") == 0)
            {
                bpm_addSkippedWindows(&harness_Estimator, (uint32_t)strtoul(arguments, NULL, 10));
            }
            else if(strcmp(command, "finalize") == 0)
            {
                harness_finalize(arguments);
            }
            else if(strcmp(command, "refine") == 0)
            {
                harness_refine(arguments);
            }
            else if(strcmp(command, "correlate") == 0)
            {
                harness_correlate(arguments);
            }
            else if(strcmp(command, "state") == 0)
            {
                harness_state();
            }
            else
            {
                fprintf(stderr, "unknown command %s\n", command);
                status = 2;
            }
        }
    }

    return status;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static enum bpm_reason harness_reason(const char *name)
{
    enum bpm_reason reason = BPM_REASON_NONE;

    for(size_t index = 0U; index < (sizeof(harness_ReasonNames) / sizeof(harness_ReasonNames[0])); index++)
    {
        if(strcmp(name, harness_ReasonNames[index]) == 0)
        {
            reason = (enum bpm_reason)index;
        }
    }

    return reason;
}

static void harness_printDecision(uint32_t count, const struct bpm_window_decision *decision)
{
    printf("decision %" PRIu32 " %d %.6f %.6f %s %" PRIu64 " %" PRIu64 " %" PRIu32 "\n",
           count,
           decision->accepted ? 1 : 0,
           (double)decision->beatsPerMinute,
           (double)decision->strength,
           harness_ReasonNames[decision->reason],
           decision->firstSample,
           decision->lastSample,
           harness_Estimator.holdRule.heldShift);
}

static void harness_decide(uint32_t count, const struct bpm_clipping_and_silence_counts *counts)
{
    const bool isIntact = bpm_copyWindow(&harness_Estimator, &harness_Store, count);

    if(isIntact)
    {
        const struct bpm_window_decision decision = bpm_decideWindow(&harness_Estimator, counts, count);

        harness_printDecision(count, &decision);
    }
    else
    {
        printf("late %" PRIu32 "\n", count);
    }
}

static void harness_writeValue(float value)
{
    const uint32_t count = (uint32_t)atomic_load(&harness_Store.startedCount);

    bpm_writeEnvelopeValue(&harness_Store, count, value);
}

static void harness_afterWindowValueCopy(uint32_t value)
{
    if(value == 0U)
    {
        for(uint32_t write = 0U; write < harness_WritesDuringCopy; write++)
        {
            harness_writeValue((float)atomic_load(&harness_Store.startedCount));
        }
    }
}

static void harness_audio(char *arguments)
{
    char *cursor = arguments;
    const size_t blockSize = (size_t)strtoul(cursor, &cursor, 10);
    float block[HARNESS_MAXIMUM_BLOCK];
    size_t blockFill = 0U;
    bool isEnd = false;

    while(!isEnd)
    {
        char *next = NULL;
        const float sample = strtof(cursor, &next);

        isEnd = (next == cursor);

        if(!isEnd)
        {
            block[blockFill] = sample;
            blockFill++;
            cursor = next;
        }

        if((blockFill == blockSize) || (isEnd && (blockFill > 0U)))
        {
            const uint32_t before = (uint32_t)atomic_load(&harness_Store.startedCount);

            filter_processBlock(&harness_Filter, block, block, blockFill);

            const uint32_t after = bpm_addFilteredBlock(&harness_Envelope, &harness_Store, block, blockFill);

            for(uint32_t index = before; index < after; index++)
            {
                float value = 0.0f;
                const unsigned int bits = atomic_load(&harness_Store.values[index % BPM_STORE_SIZE]);

                memcpy(&value, &bits, sizeof(value));
                printf("value %" PRIu32 " %.9g\n", index, (double)value);
            }

            printf("count %" PRIu32 "\n", after);
            blockFill = 0U;

            const uint32_t updateCount = (after - (after % BPM_UPDATE_INTERVAL));

            if((updateCount >= BPM_WINDOW_SIZE) && (updateCount > before))
            {
                const struct bpm_clipping_and_silence_counts counts = {.clippedSamples = 0U, .silentSamples = 0U};

                harness_decide(updateCount, &counts);
            }
        }
    }
}

static void harness_values(char *arguments)
{
    char *cursor = arguments;
    struct bpm_clipping_and_silence_counts counts;
    bool isEnd = false;

    counts.clippedSamples = (uint32_t)strtoul(cursor, &cursor, 10);
    counts.silentSamples = (uint32_t)strtoul(cursor, &cursor, 10);

    while(!isEnd)
    {
        char *next = NULL;
        const float value = strtof(cursor, &next);

        isEnd = (next == cursor);

        if(!isEnd)
        {
            cursor = next;
            harness_writeValue(value);

            const uint32_t count = (uint32_t)atomic_load(&harness_Store.startedCount);

            if((count >= BPM_WINDOW_SIZE) && ((count % BPM_UPDATE_INTERVAL) == 0U))
            {
                harness_decide(count, &counts);
            }
        }
    }
}

static void harness_window(char *arguments)
{
    char *cursor = arguments;
    struct bpm_clipping_and_silence_counts counts;
    const uint32_t count = (uint32_t)strtoul(cursor, &cursor, 10);

    counts.clippedSamples = (uint32_t)strtoul(cursor, &cursor, 10);
    counts.silentSamples = (uint32_t)strtoul(cursor, &cursor, 10);

    for(uint32_t index = count - BPM_WINDOW_SIZE; index < count; index++)
    {
        bpm_writeEnvelopeValue(&harness_Store, index, strtof(cursor, &cursor));
    }

    harness_decide(count, &counts);
}

static void harness_copy(char *arguments)
{
    char *cursor = arguments;
    const uint32_t count = (uint32_t)strtoul(cursor, &cursor, 10);
    const uint32_t extraWrites = (uint32_t)strtoul(cursor, &cursor, 10);
    bool isMatch = true;

    bpm_beginEnvelope(&harness_Envelope, &harness_Store);

    for(uint32_t index = 0U; index < count; index++)
    {
        harness_writeValue((float)index);
    }

    harness_WritesDuringCopy = extraWrites;

    const bool isIntact = bpm_copyWindow(&harness_Estimator, &harness_Store, count);

    harness_WritesDuringCopy = 0U;

    for(uint32_t index = 0U; index < BPM_WINDOW_SIZE; index++)
    {
        isMatch = isMatch && (harness_Estimator.window[index] == (float)((count - BPM_WINDOW_SIZE) + index));
    }

    printf("copy %d %d %" PRIu32 "\n", isIntact ? 1 : 0, isMatch ? 1 : 0, (uint32_t)atomic_load(&harness_Store.startedCount));
}

static void harness_collect(char *arguments, bool isAccepted)
{
    char *cursor = arguments;
    struct bpm_window_decision decision = {.accepted = isAccepted, .beatsPerMinute = 0.0f, .strength = 0.5f, .reason = BPM_REASON_NONE};

    if(isAccepted)
    {
        decision.beatsPerMinute = strtof(cursor, &cursor);
    }
    else
    {
        char name[32] = {0};
        int consumed = 0;

        (void)sscanf(cursor, "%31s%n", name, &consumed);
        cursor += consumed;
        decision.reason = harness_reason(name);
    }

    decision.firstSample = strtoull(cursor, &cursor, 10);
    decision.lastSample = strtoull(cursor, &cursor, 10);
    bpm_collectDecision(&harness_Estimator.session, &decision);
}

static void harness_finalize(char *arguments)
{
    const uint64_t length = strtoull(arguments, NULL, 10);
    const struct bpm_session_result result = bpm_finalizeSession(&harness_Estimator, length);

    printf("result %d %.6f %s %" PRIu64 "\n", result.valid ? 1 : 0, (double)result.beatsPerMinute, harness_ReasonNames[result.reason], result.coveredSamples);
}

static void harness_refine(char *arguments)
{
    char *cursor = arguments;
    const uint32_t shift = (uint32_t)strtoul(cursor, &cursor, 10);

    for(uint32_t neighbour = shift - 1U; neighbour <= (shift + 1U); neighbour++)
    {
        harness_Estimator.correlation[neighbour - BPM_SHORTEST_CORRELATION_SHIFT] = strtof(cursor, &cursor);
    }

    printf("period %.9g\n", (double)bpm_refinePeriod(&harness_Estimator, shift));
}

static void harness_correlate(char *arguments)
{
    char *cursor = arguments;

    for(uint32_t index = 0U; index < BPM_WINDOW_SIZE; index++)
    {
        harness_Estimator.window[index] = strtof(cursor, &cursor);
    }

    bpm_correlateWindow(&harness_Estimator);
    printf("correlation");

    for(uint32_t index = 0U; index < BPM_CORRELATION_SIZE; index++)
    {
        printf(" %.9g", (double)harness_Estimator.correlation[index]);
    }

    printf("\n");
}

static void harness_state(void)
{
    const struct bpm_session_collection *session = &harness_Estimator.session;
    uint64_t histogramTotal = 0U;

    for(uint32_t bin = 0U; bin < BPM_HISTOGRAM_SIZE; bin++)
    {
        histogramTotal += session->histogram[bin];
    }

    printf("state held=%" PRIu32 " disagreements=%" PRIu32 " weak=%" PRIu32 " accepted=%" PRIu32 " rejected=%" PRIu32 " histogram=%" PRIu64 " covered=%" PRIu64 " coveredEnd=%" PRIu64,
           harness_Estimator.holdRule.heldShift,
           harness_Estimator.holdRule.disagreementCount,
           harness_Estimator.holdRule.weakUpdateCount,
           session->acceptedWindowCount,
           session->rejectedWindowCount,
           histogramTotal,
           session->coveredSamples,
           session->coveredEndSample);

    for(uint32_t index = 0U; index < BPM_REJECTION_REASON_COUNT; index++)
    {
        printf(" %s=%" PRIu32, harness_ReasonNames[index + 1U], session->rejectionCounts[index]);
    }

    printf("\n");
}
