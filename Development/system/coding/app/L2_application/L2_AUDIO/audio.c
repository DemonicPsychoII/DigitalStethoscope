/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Implementation of the L2_AUDIO module: the audio thread and the BPM worker.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "audio.h"

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "audio_bpm.h"
#include "audio_processing.h"
#include "bpm.h"
#include "i2s.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define AUDIO_THREAD_STACK_SIZE (2048) /**< Stack size of the audio thread. */
#define AUDIO_THREAD_PRIORITY   (1)    /**< Highest application thread priority. */

#define AUDIO_BPM_WORKER_STACK_SIZE (2048) /**< P29-WORKER. */
#define AUDIO_BPM_WORKER_PRIORITY   (7)    /**< P29-WORKER: below L2_CONTROL, above L2_COMMUNICATION. */

#define AUDIO_COMMAND_QUEUE_LENGTH (4)

/** One debug report per second: 250 blocks of 4 ms. */
#define AUDIO_PROCESSING_REPORT_BLOCKS (250U)

/** Volume until L2_CONTROL passes the first reading: silent output. */
#define AUDIO_SAFE_VOLUME_PERCENT (0)

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Entry of the command queue. */
struct audio_command_message
{
    enum audio_command command;
    uint32_t sessionIdentity; /**< Session that AUDIO_COMMAND_START begins. */
};

/** Block processing times of one stream, in CPU cycles. */
struct audio_processing_time
{
    uint32_t processedBlocks;   /**< Blocks since Start. */
    uint32_t longestSinceStart; /**< Longest block since Start. */
    uint32_t blocksInReport;    /**< Blocks since the last report. */
    uint32_t longestInReport;   /**< Longest block since the last report. */
    uint64_t totalInReport;     /**< Sum since the last report; 64 bits because 250 slow blocks can exceed 32 bits of cycles. */
};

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

static struct audio_handlers audio_Handlers; /**< Set before the threads start; only read afterwards. */

/** Set at boot before the thread starts, afterwards only by the audio thread; a fault lasts until the device restarts. */
static bool audio_HasFault;

K_THREAD_STACK_DEFINE(audio_Stack, AUDIO_THREAD_STACK_SIZE);
K_THREAD_STACK_DEFINE(audio_BpmWorkerStack, AUDIO_BPM_WORKER_STACK_SIZE);
K_MSGQ_DEFINE(audio_Commands, sizeof(struct audio_command_message), AUDIO_COMMAND_QUEUE_LENGTH, 4);

/** Wakes the BPM worker; counts at most to 1, so the audio thread never waits on it. */
K_SEM_DEFINE(audio_BpmWorkerWakeUp, 0, 1);

static struct k_thread audio_ThreadData;
static struct k_thread audio_BpmWorkerThreadData;

/** Written by L2_CONTROL, read by the audio thread once per block; atomic, so neither side waits. */
static atomic_t audio_VolumePercent = ATOMIC_INIT(AUDIO_SAFE_VOLUME_PERCENT);

/** Written by L2_CONTROL, read by the audio thread once per block. */
static atomic_t audio_RequestedPath = ATOMIC_INIT(AUDIO_LISTENING_PATH_RAW);

/** Mono working buffer of the audio thread: left-aligned 24-bit samples with the low 8 bits cleared. */
static int32_t audio_MonoSamples[I2S_FRAMES_PER_BLOCK];

/** Output of the BPM filter for the current block, the analysis input. */
static float audio_BpmFilteredSamples[I2S_FRAMES_PER_BLOCK];

/* Only the audio thread uses these. */
static struct audio_listening_paths audio_ListeningPaths;
static struct audio_bpm_session audio_BpmSession;

/* Shared by the audio thread and the BPM worker through atomic objects only. */
static struct bpm_envelope_store audio_EnvelopeStore;
static struct audio_bpm_signals audio_BpmSignals;

/** Only the BPM worker uses it. */
static struct audio_bpm_worker audio_BpmWorker;

/** Cycle count of the oldest wake-up the BPM worker has not taken yet; 0 when none is pending. */
static atomic_t audio_BpmWakeUpCycle = ATOMIC_INIT(0);

static struct k_spinlock audio_ReportSlotLock; /**< Protects both report slots between the BPM worker and L2_CONTROL. */
static bool audio_HasMinimumLengthReport;
static uint32_t audio_MinimumLengthSessionIdentity;
static bool audio_HasSessionOutcome;
static struct audio_session_outcome audio_SessionOutcome;

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

/**
 * @brief Wait for commands and run the block loop while started.
 *
 * @param[in] first Unused.
 * @param[in] second Unused.
 * @param[in] third Unused.
 */
static void audio_thread(void *first, void *second, void *third);

/**
 * @brief Start both links and the session, run the block loop until Stop or a fault, then end the session and stop or drop both links.
 *
 * @param[in] sessionIdentity Identity of the session from L2_CONTROL.
 *
 * @return I2S_RESULT_OK after a normal Stop, otherwise the link that failed.
 */
static enum i2s_result audio_runStream(uint32_t sessionIdentity);

/**
 * @brief Move one block from the microphone to the DAC: read, run the listening paths and the session, send.
 *
 * @param[out] processingCycles CPU cycles from the received block to the queued TX block; the wait for the block is not included.
 *
 * @return I2S_RESULT_OK, or the link that failed.
 */
static enum i2s_result audio_processBlock(uint32_t *processingCycles);

/**
 * @brief Add the processing time of one block and log a debug report every AUDIO_PROCESSING_REPORT_BLOCKS blocks.
 *
 * @param[in,out] processingTime Processing times of the current stream.
 * @param[in] processingCycles Processing time of the block, in CPU cycles.
 */
static void audio_recordProcessingTime(struct audio_processing_time *processingTime, uint32_t processingCycles);

/**
 * @brief Check the command queue without waiting.
 *
 * @return True if Stop was requested.
 */
static bool audio_isStopRequested(void);

/**
 * @brief Catalogue code of a failed link.
 *
 * @param[in] result Result of an I2S operation.
 *
 * @return FEEDBACK_NONE for I2S_RESULT_OK, otherwise the code of the failed link.
 */
static enum feedback_code audio_getFaultCode(enum i2s_result result);

/**
 * @brief Wait for the wake-up, run one worker step and publish its reports.
 *
 * @param[in] first Unused.
 * @param[in] second Unused.
 * @param[in] third Unused.
 */
static void audio_bpmWorkerThread(void *first, void *second, void *third);

/**
 * @brief Note the cycle count of the first wake-up since the worker last woke, then wake the BPM worker.
 */
static void audio_wakeBpmWorker(void);

/**
 * @brief Pass the validity update to L2_CONTROL, then put the minimum length and the outcome into their slots.
 *
 * @param[in] reports Reports of one worker step.
 */
static void audio_publishBpmReports(const struct audio_bpm_reports *reports);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

LOG_MODULE_REGISTER(audio, LOG_LEVEL_DBG);

#include <math.h>
extern uint32_t bpm_StageCycles[5];
extern uint32_t audio_CopyStartCycle;
extern uint32_t audio_CopyEndCycle;

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

enum feedback_code audio_init(const struct audio_handlers *handlers)
{
    audio_Handlers = *handlers;
    audio_initializeBpmWorker(&audio_BpmWorker);

    enum feedback_code result = audio_getFaultCode(i2s_initialize());

    audio_HasFault = (result != FEEDBACK_NONE);

    (void)k_thread_create(&audio_ThreadData,
                          audio_Stack,
                          K_THREAD_STACK_SIZEOF(audio_Stack),
                          audio_thread,
                          NULL,
                          NULL,
                          NULL,
                          AUDIO_THREAD_PRIORITY,
                          0,
                          K_FOREVER);

    (void)k_thread_name_set(&audio_ThreadData, "audio");

    (void)k_thread_create(&audio_BpmWorkerThreadData,
                          audio_BpmWorkerStack,
                          K_THREAD_STACK_SIZEOF(audio_BpmWorkerStack),
                          audio_bpmWorkerThread,
                          NULL,
                          NULL,
                          NULL,
                          AUDIO_BPM_WORKER_PRIORITY,
                          0,
                          K_FOREVER);

    (void)k_thread_name_set(&audio_BpmWorkerThreadData, "bpm_worker");
    k_thread_start(&audio_BpmWorkerThreadData);
    k_thread_start(&audio_ThreadData);

    return result;
}

int audio_postCommand(enum audio_command command, uint32_t sessionIdentity)
{
    const struct audio_command_message message = {
        .command = command,
        .sessionIdentity = sessionIdentity,
    };

    return k_msgq_put(&audio_Commands, &message, K_NO_WAIT);
}

void audio_setVolume(uint8_t volumePercent)
{
    uint32_t clampedPercent = MIN((uint32_t)volumePercent, AUDIO_FULL_VOLUME_PERCENT);

    (void)atomic_set(&audio_VolumePercent, (atomic_val_t)clampedPercent);
}

void audio_setListeningPath(enum audio_listening_path path)
{
    (void)atomic_set(&audio_RequestedPath, (atomic_val_t)path);
}

bool audio_takeMinimumLengthReport(uint32_t *sessionIdentity)
{
    k_spinlock_key_t key = k_spin_lock(&audio_ReportSlotLock);
    const bool hasReport = audio_HasMinimumLengthReport;

    *sessionIdentity = audio_MinimumLengthSessionIdentity;
    audio_HasMinimumLengthReport = false;
    k_spin_unlock(&audio_ReportSlotLock, key);

    return hasReport;
}

bool audio_takeSessionOutcome(struct audio_session_outcome *outcome)
{
    k_spinlock_key_t key = k_spin_lock(&audio_ReportSlotLock);
    const bool hasOutcome = audio_HasSessionOutcome;

    *outcome = audio_SessionOutcome;
    audio_HasSessionOutcome = false;
    k_spin_unlock(&audio_ReportSlotLock, key);

    return hasOutcome;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static void audio_thread(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);

    for(;;)
    {
        struct audio_command_message message = {
            .command = AUDIO_COMMAND_STOP,
            .sessionIdentity = 0U,
        };

        (void)k_msgq_get(&audio_Commands, &message, K_FOREVER);

        if((message.command == AUDIO_COMMAND_START) && !audio_HasFault)
        {
            audio_HasFault = (audio_runStream(message.sessionIdentity) != I2S_RESULT_OK);
        }
    }
}

static enum i2s_result audio_runStream(uint32_t sessionIdentity)
{
    enum i2s_result result = i2s_start();
    bool isStopRequested = false;
    struct audio_processing_time processingTime = {0};
    uint32_t processingCycles = 0U;

    if(result == I2S_RESULT_OK)
    {
        const enum audio_listening_path requestedPath = (enum audio_listening_path)atomic_get(&audio_RequestedPath);

        audio_beginListeningPaths(&audio_ListeningPaths, requestedPath);
        audio_beginBpmSession(&audio_BpmSession, &audio_EnvelopeStore, &audio_BpmSignals, sessionIdentity);
        audio_wakeBpmWorker();
        audio_Handlers.event(AUDIO_EVENT_STARTED, FEEDBACK_NONE);

        while((result == I2S_RESULT_OK) && !isStopRequested)
        {
            result = audio_processBlock(&processingCycles);

            if(result == I2S_RESULT_OK)
            {
                audio_recordProcessingTime(&processingTime, processingCycles);
                isStopRequested = audio_isStopRequested();
            }
        }

        /* A fault ends the session too, so the worker returns to Idle; L2_CONTROL discards that outcome. */
        const bool isSessionEnded = audio_endBpmSession(&audio_BpmSession, &audio_BpmSignals);

        if(isSessionEnded)
        {
            audio_wakeBpmWorker();
        }

        if(result == I2S_RESULT_OK)
        {
            result = i2s_stop();
        }

        if(result != I2S_RESULT_OK)
        {
            (void)i2s_abort();
        }

        LOG_DBG("Stream ended after %u blocks; longest block processing %u us",
                processingTime.processedBlocks,
                k_cyc_to_us_ceil32(processingTime.longestSinceStart));
    }

    if(result == I2S_RESULT_OK)
    {
        audio_Handlers.event(AUDIO_EVENT_STOPPED, FEEDBACK_NONE);
    }
    else
    {
        audio_Handlers.event(AUDIO_EVENT_FAULT, audio_getFaultCode(result));
    }

    return result;
}

static enum i2s_result audio_processBlock(uint32_t *processingCycles)
{
    int32_t *receivedFrames = NULL;
    int32_t *transmitFrames = NULL;
    uint32_t frame = 0U;
    uint32_t startCycle = 0U;
    enum i2s_result result = i2s_receiveBlock(&receivedFrames);

    if(result == I2S_RESULT_OK)
    {
        startCycle = k_cycle_get_32();

        for(frame = 0U; frame < I2S_FRAMES_PER_BLOCK; frame++)
        {
            uint32_t leftSlot = (uint32_t)receivedFrames[frame * I2S_SLOTS_PER_FRAME];

            audio_MonoSamples[frame] = (int32_t)(leftSlot & AUDIO_SAMPLE_MASK);
        }

        result = i2s_releaseReceivedBlock(receivedFrames);
    }

    if(result == I2S_RESULT_OK)
    {
        const enum audio_listening_path requestedPath = (enum audio_listening_path)atomic_get(&audio_RequestedPath);
        const uint32_t volumePercent = (uint32_t)atomic_get(&audio_VolumePercent);
        struct bpm_clipping_and_silence_counts blockCounts = {0};

        audio_countClippedAndSilentSamples(audio_MonoSamples, I2S_FRAMES_PER_BLOCK, &blockCounts);
        audio_processListeningBlock(&audio_ListeningPaths,
                                    audio_MonoSamples,
                                    audio_BpmFilteredSamples,
                                    audio_MonoSamples,
                                    I2S_FRAMES_PER_BLOCK,
                                    requestedPath,
                                    volumePercent);

        const bool isWorkerSignalled = audio_addBpmSessionBlock(&audio_BpmSession,
                                                                &audio_EnvelopeStore,
                                                                &audio_BpmSignals,
                                                                audio_BpmFilteredSamples,
                                                                &blockCounts,
                                                                I2S_FRAMES_PER_BLOCK);

        if(isWorkerSignalled)
        {
            audio_wakeBpmWorker();
        }

        result = i2s_allocateTransmitBlock(&transmitFrames);
    }

    if(result == I2S_RESULT_OK)
    {
        for(frame = 0U; frame < I2S_FRAMES_PER_BLOCK; frame++)
        {
            transmitFrames[frame * I2S_SLOTS_PER_FRAME] = audio_MonoSamples[frame];
            transmitFrames[(frame * I2S_SLOTS_PER_FRAME) + 1U] = audio_MonoSamples[frame];
        }

        result = i2s_transmitBlock(transmitFrames);
    }

    *processingCycles = k_cycle_get_32() - startCycle;

    return result;
}

static void audio_recordProcessingTime(struct audio_processing_time *processingTime, uint32_t processingCycles)
{
    processingTime->processedBlocks++;
    processingTime->blocksInReport++;
    processingTime->totalInReport += processingCycles;
    processingTime->longestInReport = MAX(processingTime->longestInReport, processingCycles);
    processingTime->longestSinceStart = MAX(processingTime->longestSinceStart, processingCycles);

    if(processingTime->blocksInReport >= AUDIO_PROCESSING_REPORT_BLOCKS)
    {
        uint32_t meanCycles = (uint32_t)(processingTime->totalInReport / processingTime->blocksInReport);

        LOG_DBG("Block processing over %u blocks: longest %u us, mean %u us; longest since Start %u us",
                processingTime->blocksInReport,
                k_cyc_to_us_ceil32(processingTime->longestInReport),
                k_cyc_to_us_ceil32(meanCycles),
                k_cyc_to_us_ceil32(processingTime->longestSinceStart));

        processingTime->blocksInReport = 0U;
        processingTime->longestInReport = 0U;
        processingTime->totalInReport = 0U;
    }
}

static bool audio_isStopRequested(void)
{
    bool isStopRequested = false;
    struct audio_command_message message = {
        .command = AUDIO_COMMAND_START,
        .sessionIdentity = 0U,
    };
    bool isCommandReceived = (k_msgq_get(&audio_Commands, &message, K_NO_WAIT) == 0);

    while(!isStopRequested && isCommandReceived)
    {
        isStopRequested = (message.command == AUDIO_COMMAND_STOP);

        if(!isStopRequested)
        {
            isCommandReceived = (k_msgq_get(&audio_Commands, &message, K_NO_WAIT) == 0);
        }
    }

    return isStopRequested;
}

static enum feedback_code audio_getFaultCode(enum i2s_result result)
{
    enum feedback_code code = FEEDBACK_NONE;

    switch(result)
    {
    case I2S_RESULT_MICROPHONE_FAILURE:
        code = FEEDBACK_MICROPHONE_FAILURE;
        break;

    case I2S_RESULT_OUTPUT_FAILURE:
        code = FEEDBACK_AUDIO_OUTPUT_FAILURE;
        break;

    default:
        code = FEEDBACK_NONE;
        break;
    }

    return code;
}

static void audio_bpmWorkerThread(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);

    uint32_t longestProcessingCycles = 0U;
    uint32_t longestLatencyCycles = 0U;

    {
        static float benchmarkWindow[800];
        volatile float sink = 0.0f;
        uint32_t cycles[6];
        const unsigned int key = irq_lock();

        for(uint32_t index = 0U; index < 800U; index++)
        {
            benchmarkWindow[index] = 1.0f + ((float)(index % 97U) * 0.013f);
        }

        cycles[0] = k_cycle_get_32();
        for(uint32_t index = 0U; index < 800U; index++)
        {
            sink += logf(benchmarkWindow[index]);
        }
        cycles[1] = k_cycle_get_32();
        for(uint32_t index = 0U; index < 800U; index++)
        {
            sink += benchmarkWindow[index] / (sink + 3.0f);
        }
        cycles[2] = k_cycle_get_32();
        for(uint32_t index = 0U; index < 183U; index++)
        {
            sink += sqrtf(benchmarkWindow[index] * benchmarkWindow[index + 1U]);
        }
        cycles[3] = k_cycle_get_32();
        for(uint32_t shift = 201U; shift >= 19U; shift--)
        {
            float product = 0.0f;

            for(uint32_t index = 0U; index < (800U - shift); index++)
            {
                product += benchmarkWindow[index] * benchmarkWindow[index + shift];
            }

            sink += product;
        }
        cycles[4] = k_cycle_get_32();
        irq_unlock(key);
        LOG_INF("BENCH cycles: 800 logf %u, 800 div %u, 183 sqrtf %u, 126270 mac %u (sink %d)",
                cycles[1] - cycles[0],
                cycles[2] - cycles[1],
                cycles[3] - cycles[2],
                cycles[4] - cycles[3],
                (int)sink);
    }

    for(;;)
    {
        struct audio_bpm_reports reports;
        struct k_thread_runtime_stats statsBefore;
        struct k_thread_runtime_stats statsAfter;

        (void)k_sem_take(&audio_BpmWorkerWakeUp, K_FOREVER);

        const uint32_t wakeUpCycle = (uint32_t)atomic_set(&audio_BpmWakeUpCycle, 0);

        (void)memset(bpm_StageCycles, 0, sizeof(bpm_StageCycles));
        audio_CopyStartCycle = 0U;
        audio_CopyEndCycle = 0U;
        (void)k_thread_runtime_stats_get(k_current_get(), &statsBefore);
        const uint32_t startCycle = k_cycle_get_32();

        audio_runBpmWorkerStep(&audio_BpmWorker, &audio_EnvelopeStore, &audio_BpmSignals, &reports);

        const uint32_t endCycle = k_cycle_get_32();
        (void)k_thread_runtime_stats_get(k_current_get(), &statsAfter);

        if(bpm_StageCycles[4] != 0U)
        {
            LOG_INF("RAW copy %u log %u correlate %u decide %u collect %u wall %u cpu %u latency %u",
                    audio_CopyEndCycle - audio_CopyStartCycle,
                    bpm_StageCycles[1] - bpm_StageCycles[0],
                    (bpm_StageCycles[2] != 0U) ? (bpm_StageCycles[2] - bpm_StageCycles[1]) : 0U,
                    (bpm_StageCycles[3] != 0U) ? (bpm_StageCycles[3] - bpm_StageCycles[2]) : 0U,
                    bpm_StageCycles[4] - ((bpm_StageCycles[3] != 0U) ? bpm_StageCycles[3] : bpm_StageCycles[1]),
                    endCycle - startCycle,
                    (uint32_t)(statsAfter.execution_cycles - statsBefore.execution_cycles),
                    (wakeUpCycle != 0U) ? (endCycle - wakeUpCycle) : 0U);
        }
        const uint32_t processingCycles = endCycle - startCycle;
        const uint32_t latencyCycles = ((wakeUpCycle != 0U) ? (endCycle - wakeUpCycle) : processingCycles);

        audio_publishBpmReports(&reports);

        longestProcessingCycles = MAX(longestProcessingCycles, processingCycles);
        longestLatencyCycles = MAX(longestLatencyCycles, latencyCycles);
        LOG_DBG("BPM worker step: processing %u us, signal to decision %u us; longest since boot %u us and %u us",
                k_cyc_to_us_ceil32(processingCycles),
                k_cyc_to_us_ceil32(latencyCycles),
                k_cyc_to_us_ceil32(longestProcessingCycles),
                k_cyc_to_us_ceil32(longestLatencyCycles));
    }
}

static void audio_wakeBpmWorker(void)
{
    /* Bit 0 is set so that a cycle count of 0 still marks a pending wake-up. */
    (void)atomic_cas(&audio_BpmWakeUpCycle, 0, (atomic_val_t)(k_cycle_get_32() | 1U));
    k_sem_give(&audio_BpmWorkerWakeUp);
}

static void audio_publishBpmReports(const struct audio_bpm_reports *reports)
{
    if(reports->hasValidityUpdate)
    {
        audio_Handlers.validityUpdate(&reports->validityUpdate);
    }

    if(reports->hasMinimumLength)
    {
        k_spinlock_key_t key = k_spin_lock(&audio_ReportSlotLock);

        audio_MinimumLengthSessionIdentity = reports->minimumLengthSessionIdentity;
        audio_HasMinimumLengthReport = true;
        k_spin_unlock(&audio_ReportSlotLock, key);

        audio_Handlers.reportSignal();
    }

    if(reports->hasOutcome)
    {
        k_spinlock_key_t key = k_spin_lock(&audio_ReportSlotLock);

        audio_SessionOutcome = reports->outcome;
        audio_HasSessionOutcome = true;
        k_spin_unlock(&audio_ReportSlotLock, key);

        audio_Handlers.reportSignal();
    }
}

/** @} */
