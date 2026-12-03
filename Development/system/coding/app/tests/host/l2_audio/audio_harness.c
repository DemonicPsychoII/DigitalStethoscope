/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/* Host harness for the pure parts of L2_AUDIO: listening paths, BPM session and BPM worker step.
 *
 *   listen <volume> <path> [<block> <path>]...   reads one 24-bit sample per line from stdin and
 *                                                processes it in blocks of 64, switching to path at
 *                                                block; prints "output raw murmur bpm" per sample,
 *                                                with murmur and bpm from separate reference filters
 *   partial <volume> <path>                    runs the same playback in blocks of 37
 *   counts                                       reads samples; prints "clipped silent"
 *   policy                                       prints "state signal reaches action next" for every case
 *   session <blocks> <workerEveryBlocks>         runs a synthetic 75 BPM heartbeat through the listening
 *                                                paths, the session and the worker; the worker runs every
 *                                                workerEveryBlocks blocks when woken, or with 0 only after
 *                                                the end; prints the reports in order, then
 *                                                "handled <last handled count> <update record count>"
 *
 * Paths: 0 Raw, 1 Murmur, 2 BPM.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "audio_bpm.h"
#include "audio_processing.h"

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define HARNESS_BLOCK_SIZE         64U
#define HARNESS_PARTIAL_BLOCK_SIZE 37U
#define HARNESS_MAXIMUM_SAMPLES    64000U
#define HARNESS_MAXIMUM_SWITCHES   8U
#define HARNESS_SESSION_IDENTITY   7U
#define HARNESS_SAMPLE_RATE_HZ     16000.0
#define HARNESS_BEAT_PERIOD_S      0.8
#define HARNESS_PI                 3.14159265358979323846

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

static int32_t harness_Input[HARNESS_MAXIMUM_SAMPLES];

static struct audio_listening_paths harness_Paths;
static struct audio_bpm_session harness_Session;
static struct bpm_envelope_store harness_Store;
static struct audio_bpm_signals harness_Signals;
static struct audio_bpm_worker harness_Worker;

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

static size_t harness_readSamples(void);
static int harness_listen(int argumentCount, char **arguments);
static int harness_counts(void);
static int harness_policy(void);
/* Heart-sound-like bursts at 75 BPM: S1 at 80 Hz, S2 at 120 Hz 300 ms later, over low noise. */
static int32_t harness_heartbeatSample(uint64_t sampleIndex, uint32_t *noiseState);
static void harness_printReports(const struct audio_bpm_reports *reports);
static void harness_runWorker(void);
static int harness_session(char **arguments);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

int main(int argumentCount, char **arguments)
{
    int status = 2;

    if((argumentCount >= 4) && ((strcmp(arguments[1], "listen") == 0) || (strcmp(arguments[1], "volume") == 0) || (strcmp(arguments[1], "partial") == 0)))
    {
        status = harness_listen(argumentCount, arguments);
    }
    else if((argumentCount == 2) && (strcmp(arguments[1], "counts") == 0))
    {
        status = harness_counts();
    }
    else if((argumentCount == 2) && (strcmp(arguments[1], "policy") == 0))
    {
        status = harness_policy();
    }
    else if((argumentCount == 4) && (strcmp(arguments[1], "session") == 0))
    {
        status = harness_session(arguments);
    }
    else
    {
        fprintf(stderr, "usage: listen|volume|partial|counts|policy|session\n");
    }

    return status;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static size_t harness_readSamples(void)
{
    size_t count = 0U;
    long value = 0;

    while((count < HARNESS_MAXIMUM_SAMPLES) && (scanf("%ld", &value) == 1))
    {
        harness_Input[count] = (int32_t)(value * 256L);
        count++;
    }

    return count;
}

static int harness_listen(int argumentCount, char **arguments)
{
    const size_t count = harness_readSamples();
    const size_t blockSize = ((strcmp(arguments[1], "partial") == 0) ? HARNESS_PARTIAL_BLOCK_SIZE : HARNESS_BLOCK_SIZE);
    const bool changesVolume = (strcmp(arguments[1], "volume") == 0);
    uint32_t volume = (uint32_t)strtoul(arguments[2], NULL, 10);
    enum audio_listening_path path = (enum audio_listening_path)atoi(arguments[3]);
    uint32_t switchBlocks[HARNESS_MAXIMUM_SWITCHES];
    uint32_t switchValues[HARNESS_MAXIMUM_SWITCHES];
    uint32_t switchCount = 0U;
    struct filter_instance murmurReference;
    struct filter_instance bpmReference;

    for(int index = 4; (index + 1) < argumentCount && switchCount < HARNESS_MAXIMUM_SWITCHES; index += 2)
    {
        switchBlocks[switchCount] = (uint32_t)strtoul(arguments[index], NULL, 10);
        switchValues[switchCount] = (uint32_t)strtoul(arguments[index + 1], NULL, 10);
        switchCount++;
    }

    audio_beginListeningPaths(&harness_Paths, path);
    filter_initialize(&murmurReference, FILTER_KIND_MURMUR);
    filter_initialize(&bpmReference, FILTER_KIND_BPM);

    for(size_t first = 0U; first < count; first += blockSize)
    {
        const uint32_t block = (uint32_t)(first / blockSize);
        const size_t size = ((count - first) < blockSize) ? (count - first) : blockSize;
        float raw[HARNESS_BLOCK_SIZE];
        float murmur[HARNESS_BLOCK_SIZE];
        float bpm[HARNESS_BLOCK_SIZE];
        float analysis[HARNESS_BLOCK_SIZE];
        int32_t output[HARNESS_BLOCK_SIZE];

        for(uint32_t index = 0U; index < switchCount; index++)
        {
            if(switchBlocks[index] == block)
            {
                if(changesVolume)
                {
                    volume = switchValues[index];
                }
                else
                {
                    path = (enum audio_listening_path)switchValues[index];
                }
            }
        }

        for(size_t index = 0U; index < size; index++)
        {
            raw[index] = (float)(harness_Input[first + index] / 256);
        }

        filter_processBlock(&murmurReference, raw, murmur, size);
        filter_processBlock(&bpmReference, raw, bpm, size);
        audio_processListeningBlock(&harness_Paths, &harness_Input[first], analysis, output, (uint32_t)size, path, volume);

        for(size_t index = 0U; index < size; index++)
        {
            if(analysis[index] != bpm[index])
            {
                fprintf(stderr, "analysis input differs from the BPM filter at %zu\n", first + index);
                return 1;
            }

            printf("%ld %.9g %.9g %.9g\n", (long)(output[index] / 256), raw[index], murmur[index], bpm[index]);
        }
    }

    return 0;
}

static int harness_counts(void)
{
    const size_t count = harness_readSamples();
    struct bpm_clipping_and_silence_counts counts;

    audio_countClippedAndSilentSamples(harness_Input, (uint32_t)count, &counts);
    printf("%u %u\n", counts.clippedSamples, counts.silentSamples);

    return 0;
}

static int harness_policy(void)
{
    for(int state = AUDIO_BPM_SESSION_IDLE; state <= AUDIO_BPM_SESSION_MINIMUM_REACHED; state++)
    {
        for(int signal = AUDIO_BPM_SIGNAL_BEGIN; signal <= AUDIO_BPM_SIGNAL_END; signal++)
        {
            for(int reaches = 0; reaches <= 1; reaches++)
            {
                enum audio_bpm_session_state nextState = AUDIO_BPM_SESSION_IDLE;
                const enum audio_bpm_action action = audio_decideBpmAction((enum audio_bpm_session_state)state, (enum audio_bpm_signal)signal, (reaches != 0), &nextState);

                printf("%d %d %d %d %d\n", state, signal, reaches, (int)action, (int)nextState);
            }
        }
    }

    return 0;
}

static int32_t harness_heartbeatSample(uint64_t sampleIndex, uint32_t *noiseState)
{
    const double time = ((double)sampleIndex / HARNESS_SAMPLE_RATE_HZ);
    const double phase = fmod(time, HARNESS_BEAT_PERIOD_S);
    double value = 0.0;

    if(phase < 0.06)
    {
        value = (2.0e6 * sin(HARNESS_PI * phase / 0.06) * sin(2.0 * HARNESS_PI * 80.0 * time));
    }
    else if((phase >= 0.3) && (phase < 0.35))
    {
        value = (1.2e6 * sin(HARNESS_PI * (phase - 0.3) / 0.05) * sin(2.0 * HARNESS_PI * 120.0 * time));
    }
    else
    {
        value = 0.0;
    }

    *noiseState = ((*noiseState * 1664525U) + 1013904223U);
    value += (((double)(*noiseState >> 8) / 16777216.0) - 0.5) * 4000.0;

    return ((int32_t)lround(value) * 256);
}

static void harness_printReports(const struct audio_bpm_reports *reports)
{
    if(reports->hasValidityUpdate)
    {
        printf("validity %u %d %.3f %d\n",
               reports->validityUpdate.sessionIdentity,
               reports->validityUpdate.accepted ? 1 : 0,
               reports->validityUpdate.beatsPerMinute,
               (int)reports->validityUpdate.reason);
    }

    if(reports->hasMinimumLength)
    {
        printf("minimum %u\n", reports->minimumLengthSessionIdentity);
    }

    if(reports->hasOutcome)
    {
        const struct bpm_session_collection *collection = &harness_Worker.estimator.session;

        printf("outcome %u %d %.3f %d %u %llu %u %u %u\n",
               reports->outcome.sessionIdentity,
               (int)reports->outcome.kind,
               reports->outcome.beatsPerMinute,
               (int)reports->outcome.reason,
               reports->outcome.sessionLengthSamples,
               (unsigned long long)reports->outcome.coveredSamples,
               collection->acceptedWindowCount,
               collection->rejectedWindowCount,
               collection->rejectionCounts[BPM_REASON_ANALYSIS_LATE - BPM_REASON_NO_REPEAT]);
    }
}

static void harness_runWorker(void)
{
    struct audio_bpm_reports reports;

    audio_runBpmWorkerStep(&harness_Worker, &harness_Store, &harness_Signals, &reports);
    harness_printReports(&reports);
}

static int harness_session(char **arguments)
{
    const uint32_t blockCount = (uint32_t)strtoul(arguments[2], NULL, 10);
    const uint32_t workerEveryBlocks = (uint32_t)strtoul(arguments[3], NULL, 10);
    uint32_t noiseState = 12345U;
    bool isWorkerWoken = false;

    audio_initializeBpmWorker(&harness_Worker);
    audio_beginListeningPaths(&harness_Paths, AUDIO_LISTENING_PATH_RAW);
    audio_beginBpmSession(&harness_Session, &harness_Store, &harness_Signals, HARNESS_SESSION_IDENTITY);
    isWorkerWoken = true;

    for(uint32_t block = 0U; block < blockCount; block++)
    {
        int32_t samples[HARNESS_BLOCK_SIZE];
        float analysis[HARNESS_BLOCK_SIZE];
        struct bpm_clipping_and_silence_counts counts;

        for(uint32_t index = 0U; index < HARNESS_BLOCK_SIZE; index++)
        {
            samples[index] = harness_heartbeatSample(((uint64_t)block * HARNESS_BLOCK_SIZE) + index, &noiseState);
        }

        audio_countClippedAndSilentSamples(samples, HARNESS_BLOCK_SIZE, &counts);
        audio_processListeningBlock(&harness_Paths, samples, analysis, samples, HARNESS_BLOCK_SIZE, AUDIO_LISTENING_PATH_RAW, 100U);

        if(audio_addBpmSessionBlock(&harness_Session, &harness_Store, &harness_Signals, analysis, &counts, HARNESS_BLOCK_SIZE))
        {
            isWorkerWoken = true;
        }

        if(isWorkerWoken && (workerEveryBlocks != 0U) && ((block % workerEveryBlocks) == 0U))
        {
            isWorkerWoken = false;
            harness_runWorker();
        }
    }

    (void)audio_endBpmSession(&harness_Session, &harness_Signals);
    harness_runWorker();
    printf("handled %u %u\n", harness_Worker.lastHandledCount, atomic_load(&harness_Signals.updateCount));

    return 0;
}
