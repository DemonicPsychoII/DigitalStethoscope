/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_AUDIO
 * @{
 * @file
 * Implementation of the L2_AUDIO module: audio thread and BPM worker.
 */

#include "audio.h"

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>

#include "audio_bpm.h"
#include "audio_processing.h"
#include "bpm.h"
#include "i2s.h"

#define AUDIO_THREAD_STACK_SIZE     (2048)
#define AUDIO_THREAD_PRIORITY       (1)
#define AUDIO_BPM_WORKER_STACK_SIZE (2048)
#define AUDIO_BPM_WORKER_PRIORITY   (7)
#define AUDIO_COMMAND_QUEUE_LENGTH  (4)
#define AUDIO_SAFE_VOLUME_PERCENT   (0)

struct audio_command_message
{
    enum audio_command command;
    uint32_t sessionIdentity;
};

static struct audio_handlers audio_Handlers;
static bool audio_HasFault;

K_THREAD_STACK_DEFINE(audio_Stack, AUDIO_THREAD_STACK_SIZE);
K_THREAD_STACK_DEFINE(audio_BpmWorkerStack, AUDIO_BPM_WORKER_STACK_SIZE);
K_MSGQ_DEFINE(audio_Commands, sizeof(struct audio_command_message), AUDIO_COMMAND_QUEUE_LENGTH, 4);
K_SEM_DEFINE(audio_BpmWorkerWakeUp, 0, 1);

static struct k_thread audio_ThreadData;
static struct k_thread audio_BpmWorkerThreadData;
static atomic_t audio_VolumePercent = ATOMIC_INIT(AUDIO_SAFE_VOLUME_PERCENT);
static atomic_t audio_RequestedPath = ATOMIC_INIT(AUDIO_LISTENING_PATH_RAW);

static int32_t audio_MonoSamples[I2S_FRAMES_PER_BLOCK];
static float audio_BpmFilteredSamples[I2S_FRAMES_PER_BLOCK];
static struct audio_listening_paths audio_ListeningPaths;
static struct audio_bpm_session audio_BpmSession;
static struct bpm_envelope_store audio_EnvelopeStore;
static struct audio_bpm_signals audio_BpmSignals;
static struct audio_bpm_worker audio_BpmWorker;

static struct k_spinlock audio_ReportSlotLock;
static bool audio_HasMinimumLengthReport;
static uint32_t audio_MinimumLengthSessionIdentity;
static bool audio_HasSessionOutcome;
static struct audio_session_outcome audio_SessionOutcome;

static enum feedback_code audio_getFaultCode(enum i2s_result result)
{
    return (result == I2S_RESULT_MICROPHONE_FAILURE) ? FEEDBACK_MICROPHONE_FAILURE : ((result == I2S_RESULT_OUTPUT_FAILURE) ? FEEDBACK_AUDIO_OUTPUT_FAILURE : FEEDBACK_NONE);
}

static bool audio_isStopRequested(void)
{
    struct audio_command_message message;

    while(k_msgq_get(&audio_Commands, &message, K_NO_WAIT) == 0)
    {
        if(message.command == AUDIO_COMMAND_STOP)
        {
            return true;
        }
    }

    return false;
}

static enum i2s_result audio_processBlock(void)
{
    int32_t *receivedFrames = NULL;
    enum i2s_result result = i2s_receiveBlock(&receivedFrames);
    if(result != I2S_RESULT_OK)
    {
        return result;
    }

    for(size_t frame = 0U; frame < I2S_FRAMES_PER_BLOCK; frame++)
    {
        audio_MonoSamples[frame] = (int32_t)((uint32_t)receivedFrames[frame * I2S_SLOTS_PER_FRAME] & AUDIO_SAMPLE_MASK);
    }

    result = i2s_releaseReceivedBlock(receivedFrames);
    if(result != I2S_RESULT_OK)
    {
        return result;
    }

    const enum audio_listening_path requestedPath = (enum audio_listening_path)atomic_get(&audio_RequestedPath);
    const uint32_t volumePercent = (uint32_t)atomic_get(&audio_VolumePercent);
    struct bpm_clipping_and_silence_counts blockCounts = {0};

    audio_countClippedAndSilentSamples(audio_MonoSamples, I2S_FRAMES_PER_BLOCK, &blockCounts);
    audio_processListeningBlock(&audio_ListeningPaths, audio_MonoSamples, audio_BpmFilteredSamples, audio_MonoSamples, I2S_FRAMES_PER_BLOCK, requestedPath, volumePercent);

    if(audio_addBpmSessionBlock(&audio_BpmSession, &audio_EnvelopeStore, &audio_BpmSignals, audio_BpmFilteredSamples, &blockCounts, I2S_FRAMES_PER_BLOCK))
    {
        k_sem_give(&audio_BpmWorkerWakeUp);
    }

    int32_t *transmitFrames = NULL;
    result = i2s_allocateTransmitBlock(&transmitFrames);
    if(result != I2S_RESULT_OK)
    {
        return result;
    }

    for(size_t frame = 0U; frame < I2S_FRAMES_PER_BLOCK; frame++)
    {
        transmitFrames[frame * I2S_SLOTS_PER_FRAME] = audio_MonoSamples[frame];
        transmitFrames[(frame * I2S_SLOTS_PER_FRAME) + 1U] = audio_MonoSamples[frame];
    }

    return i2s_transmitBlock(transmitFrames);
}

static enum i2s_result audio_runStream(uint32_t sessionIdentity)
{
    enum i2s_result result = i2s_start();
    if(result != I2S_RESULT_OK)
    {
        audio_Handlers.event(AUDIO_EVENT_FAULT, audio_getFaultCode(result));
        return result;
    }

    audio_beginListeningPaths(&audio_ListeningPaths, (enum audio_listening_path)atomic_get(&audio_RequestedPath));
    audio_beginBpmSession(&audio_BpmSession, &audio_EnvelopeStore, &audio_BpmSignals, sessionIdentity);
    k_sem_give(&audio_BpmWorkerWakeUp);
    audio_Handlers.event(AUDIO_EVENT_STARTED, FEEDBACK_NONE);

    do
    {
        result = audio_processBlock();
    } while((result == I2S_RESULT_OK) && !audio_isStopRequested());

    /* End the session on fault too so the worker returns to Idle; L2_CONTROL discards that outcome. */
    if(audio_endBpmSession(&audio_BpmSession, &audio_BpmSignals))
    {
        k_sem_give(&audio_BpmWorkerWakeUp);
    }

    if(result == I2S_RESULT_OK)
    {
        result = i2s_stop();
    }

    if(result != I2S_RESULT_OK)
    {
        (void)i2s_abort();
        audio_Handlers.event(AUDIO_EVENT_FAULT, audio_getFaultCode(result));
        return result;
    }

    audio_Handlers.event(AUDIO_EVENT_STOPPED, FEEDBACK_NONE);
    return I2S_RESULT_OK;
}

static void audio_thread(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);

    for(;;)
    {
        struct audio_command_message message = {.command = AUDIO_COMMAND_STOP};

        (void)k_msgq_get(&audio_Commands, &message, K_FOREVER);
        if((message.command == AUDIO_COMMAND_START) && !audio_HasFault)
        {
            audio_HasFault = (audio_runStream(message.sessionIdentity) != I2S_RESULT_OK);
        }
    }
}

static void audio_publishBpmReports(const struct audio_bpm_reports *reports)
{
    if(reports->hasValidityUpdate)
    {
        audio_Handlers.validityUpdate(&reports->validityUpdate);
    }

    if(!reports->hasMinimumLength && !reports->hasOutcome)
    {
        return;
    }

    k_spinlock_key_t key = k_spin_lock(&audio_ReportSlotLock);
    if(reports->hasMinimumLength)
    {
        audio_MinimumLengthSessionIdentity = reports->minimumLengthSessionIdentity;
        audio_HasMinimumLengthReport = true;
    }
    if(reports->hasOutcome)
    {
        audio_SessionOutcome = reports->outcome;
        audio_HasSessionOutcome = true;
    }
    k_spin_unlock(&audio_ReportSlotLock, key);

    audio_Handlers.reportSignal();
}

static void audio_bpmWorkerThread(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);

    for(;;)
    {
        struct audio_bpm_reports reports;

        (void)k_sem_take(&audio_BpmWorkerWakeUp, K_FOREVER);
        audio_runBpmWorkerStep(&audio_BpmWorker, &audio_EnvelopeStore, &audio_BpmSignals, &reports);
        audio_publishBpmReports(&reports);
    }
}

enum feedback_code audio_init(const struct audio_handlers *handlers)
{
    audio_Handlers = *handlers;
    audio_initializeBpmWorker(&audio_BpmWorker);

    enum feedback_code result = audio_getFaultCode(i2s_initialize());
    audio_HasFault = (result != FEEDBACK_NONE);

    (void)k_thread_create(&audio_ThreadData, audio_Stack, K_THREAD_STACK_SIZEOF(audio_Stack), audio_thread, NULL, NULL, NULL, AUDIO_THREAD_PRIORITY, 0, K_FOREVER);
    (void)k_thread_name_set(&audio_ThreadData, "audio");

    (void)k_thread_create(&audio_BpmWorkerThreadData, audio_BpmWorkerStack, K_THREAD_STACK_SIZEOF(audio_BpmWorkerStack), audio_bpmWorkerThread, NULL, NULL, NULL, AUDIO_BPM_WORKER_PRIORITY, 0, K_FOREVER);
    (void)k_thread_name_set(&audio_BpmWorkerThreadData, "bpm_worker");

    k_thread_start(&audio_BpmWorkerThreadData);
    k_thread_start(&audio_ThreadData);

    return result;
}

int audio_postCommand(enum audio_command command, uint32_t sessionIdentity)
{
    const struct audio_command_message message = {.command = command, .sessionIdentity = sessionIdentity};
    return k_msgq_put(&audio_Commands, &message, K_NO_WAIT);
}

void audio_setVolume(uint8_t volumePercent)
{
    (void)atomic_set(&audio_VolumePercent, (atomic_val_t)MIN((uint32_t)volumePercent, AUDIO_FULL_VOLUME_PERCENT));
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

/** @} */
