/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/* Host harness for the handoff between L2_AUDIO and L2_CONTROL.
 *
 * Compiles the production control.c and audio.c into this file with host stand-ins for the kernel,
 * L1_I2S, L1_PHYSICALINTERFACE and L2_COMMUNICATION. The harness plays the input handlers, the audio
 * thread and the BPM worker, and runs one pass of the control thread after each step.
 *
 *   <scenario>   runs one scenario and prints one line per observation:
 *                state <step> <state> <shown code>   after each pass of the control thread
 *                show <code>                          each code passed to L1_PHYSICALINTERFACE
 *                command <start|stop> <session>       each command sent to the audio thread
 *                communication <event>                each event sent to L2_COMMUNICATION
 *                queued <count>                       entries in the control event queue
 *                latched <code>...                    the latched errors
 *                path <path>                          listening path requested from L2_AUDIO
 *                outcome slot <0|1>                   whether the outcome slot still holds an outcome
 *                log <text>                           serial log line
 *
 * A wait on the input event lock while another poster holds it ends the harness with status 3.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>

#include "../../../L2_application/L2_AUDIO/audio.c"
#include "../../../L2_application/L2_CONTROL/control.c"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define HARNESS_HEART_RATE_BPM          72.0f
#define HARNESS_SESSION_LENGTH_SAMPLES  320000U
#define HARNESS_VALIDITY_UPDATE_REPEATS 20U
#define HARNESS_LOCK_WAIT_STATUS        3

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** One scenario of the harness. */
struct harness_scenario
{
    const char *name;
    void (*run)(void);
};

/***********************************************************************/
/* GLOBAL CONSTANTS                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL CONSTANTS                                                     */
/***********************************************************************/

static const char *const harness_stateNames[] = {
    [CONTROL_STATE_STARTUP] = "Startup",
    [CONTROL_STATE_IDLE] = "Idle",
    [CONTROL_STATE_STARTING] = "Starting",
    [CONTROL_STATE_LISTENING] = "Listening",
    [CONTROL_STATE_STOPPING] = "Stopping",
    [CONTROL_STATE_ANALYSING] = "Analysing",
    [CONTROL_STATE_SENDING] = "Sending",
    [CONTROL_STATE_HALTED] = "Halted",
};

static const char *const harness_feedbackNames[FEEDBACK_CODE_COUNT] = {
    [FEEDBACK_NONE] = "NONE",
    [FEEDBACK_MEASUREMENT_RUNNING] = "MEASUREMENT_RUNNING",
    [FEEDBACK_MEASUREMENT_MINIMUM_REACHED] = "MEASUREMENT_MINIMUM_REACHED",
    [FEEDBACK_ANALYSIS_RUNNING] = "ANALYSIS_RUNNING",
    [FEEDBACK_MEASUREMENT_INVALID] = "MEASUREMENT_INVALID",
    [FEEDBACK_CONTROL_INPUT_FAILURE] = "CONTROL_INPUT_FAILURE",
    [FEEDBACK_IDLE] = "IDLE",
    [FEEDBACK_JOIN_FAILURE] = "JOIN_FAILURE",
    [FEEDBACK_STARTUP_RUNNING] = "STARTUP_RUNNING",
    [FEEDBACK_INPUT_REJECTED] = "INPUT_REJECTED",
    [FEEDBACK_DELIVERY_SENDING] = "DELIVERY_SENDING",
    [FEEDBACK_DELIVERY_RECEIVED] = "DELIVERY_RECEIVED",
    [FEEDBACK_DELIVERY_FAILURE] = "DELIVERY_FAILURE",
};

/***********************************************************************/
/* GLOBAL VARIABLES                                                    */
/***********************************************************************/

/***********************************************************************/
/* LOCAL VARIABLES                                                     */
/***********************************************************************/

static int64_t harness_uptimeMilliseconds = 1000;
static struct k_mutex *harness_heldMutex; /**< Mutex that another poster holds, or NULL. */
static bool harness_isSwitchChangeArmed;  /**< The next release of the input lock is followed by a switch change. */
static enum physicalinterface_listening_filter harness_armedSwitchFilter;
static int harness_submissionResult = -ENOENT; /**< Result of communication_submitDelivery; -ENOENT: Wi-Fi not configured. */
static enum communication_delivery_outcome harness_deliveryOutcome = COMMUNICATION_DELIVERY_NONE;

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

static const char *harness_getFeedbackName(enum feedback_code code);
static void harness_printState(const char *step);
static void harness_printQueued(void);
static void harness_printLatched(void);
static void harness_wakeControl(const char *step);
static void harness_setSwitch(enum physicalinterface_listening_filter filter);
static void harness_setVolume(enum physicalinterface_input_status status);
static void harness_pressButton(const char *step);
static void harness_reportAudio(enum audio_event event, const char *step);
static void harness_publishMinimumLength(uint32_t sessionIdentity);
static void harness_publishOutcome(uint32_t sessionIdentity, enum audio_session_outcome_kind kind);
static void harness_postValidityUpdate(uint32_t sessionIdentity);
static void harness_boot(void);
static void harness_listenUntilAnalysing(void);
static void harness_runOutcomeAfterStopped(void);
static void harness_runOutcomeBeforeStopped(void);
static void harness_runStartWhileAnalysing(void);
static void harness_runFullQueue(void);
static void harness_runValidityUpdateWhileLocked(void);
static void harness_runHaltingFaultDuringAnalysing(void);
static void harness_runHaltingFaultWithOutcome(void);
static void harness_runSecondStartIgnoresStaleReports(void);
static void harness_runSwitchChangeAtStart(void);
static void harness_sendUntilSending(void);
static void harness_runReceiptBeforeStart(void);
static void harness_runFailureBeforeStart(void);
static void harness_runStartWhileSending(void);
static void harness_runErrorLatchedWhileSending(void);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

int main(int argumentCount, char **arguments)
{
    static const struct harness_scenario scenarios[] = {
        {"outcome_after_stopped", harness_runOutcomeAfterStopped},
        {"outcome_before_stopped", harness_runOutcomeBeforeStopped},
        {"start_while_analysing", harness_runStartWhileAnalysing},
        {"full_queue", harness_runFullQueue},
        {"validity_update_while_locked", harness_runValidityUpdateWhileLocked},
        {"halting_fault_during_analysing", harness_runHaltingFaultDuringAnalysing},
        {"halting_fault_with_outcome", harness_runHaltingFaultWithOutcome},
        {"second_start_ignores_stale_reports", harness_runSecondStartIgnoresStaleReports},
        {"switch_change_at_start", harness_runSwitchChangeAtStart},
        {"receipt_before_start", harness_runReceiptBeforeStart},
        {"failure_before_start", harness_runFailureBeforeStart},
        {"start_while_sending", harness_runStartWhileSending},
        {"error_latched_while_sending", harness_runErrorLatchedWhileSending},
    };
    int status = 2;

    for(size_t index = 0U; (argumentCount == 2) && (index < ARRAY_SIZE(scenarios)); index++)
    {
        if(strcmp(arguments[1], scenarios[index].name) == 0)
        {
            harness_boot();
            scenarios[index].run();
            status = 0;
        }
    }

    if(status != 0)
    {
        fprintf(stderr, "usage: <scenario>\n");
    }

    return status;
}

void simulation_log(const char *format, ...)
{
    va_list arguments;

    va_start(arguments, format);
    printf("log ");
    vprintf(format, arguments);
    printf("\n");
    va_end(arguments);
}

struct k_thread *k_thread_create(struct k_thread *thread, char *stack, size_t stackSize, simulation_entry entry, void *first, void *second, void *third, int priority, uint32_t options, k_timeout_t delay)
{
    ARG_UNUSED(stack);
    ARG_UNUSED(stackSize);
    ARG_UNUSED(entry);
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);
    ARG_UNUSED(priority);
    ARG_UNUSED(options);
    ARG_UNUSED(delay);

    return thread;
}

int k_thread_name_set(struct k_thread *thread, const char *name)
{
    ARG_UNUSED(thread);
    ARG_UNUSED(name);

    return 0;
}

void k_thread_start(struct k_thread *thread)
{
    ARG_UNUSED(thread);
}

int k_sem_take(struct k_sem *semaphore, k_timeout_t timeout)
{
    ARG_UNUSED(timeout);

    int result = -EAGAIN;

    if(semaphore->count > 0U)
    {
        semaphore->count--;
        result = 0;
    }

    return result;
}

void k_sem_give(struct k_sem *semaphore)
{
    if(semaphore->count < semaphore->limit)
    {
        semaphore->count++;
    }
}

k_spinlock_key_t k_spin_lock(struct k_spinlock *lock)
{
    ARG_UNUSED(lock);

    return 0;
}

void k_spin_unlock(struct k_spinlock *lock, k_spinlock_key_t key)
{
    ARG_UNUSED(key);

    /* Plays the switch handler preempting the control thread right after it read the switch. */
    if((lock == &control_InputLock) && harness_isSwitchChangeArmed)
    {
        harness_isSwitchChangeArmed = false;
        harness_setSwitch(harness_armedSwitchFilter);
    }
}

int k_sleep(k_timeout_t timeout)
{
    ARG_UNUSED(timeout);

    return 0;
}

int64_t k_uptime_ticks(void)
{
    return harness_uptimeMilliseconds;
}

uint64_t k_ticks_to_us_floor64(uint64_t ticks)
{
    return ticks * 1000U;
}

k_timepoint_t sys_timepoint_calc(k_timeout_t timeout)
{
    return simulation_calculateTimepoint(timeout, (uint64_t)harness_uptimeMilliseconds);
}

bool sys_timepoint_expired(k_timepoint_t deadline)
{
    return ((uint64_t)harness_uptimeMilliseconds >= deadline.tick);
}

k_timeout_t sys_timepoint_timeout(k_timepoint_t deadline)
{
    return simulation_remainingTimeout(deadline, (uint64_t)harness_uptimeMilliseconds);
}

int k_mutex_lock(struct k_mutex *mutex, k_timeout_t timeout)
{
    int result = 0;

    if(mutex == harness_heldMutex)
    {
        if(!K_TIMEOUT_EQ(timeout, K_NO_WAIT))
        {
            printf("blocked on a held mutex\n");
            fflush(stdout);
            exit(HARNESS_LOCK_WAIT_STATUS);
        }

        result = -EBUSY;
    }

    return result;
}

int k_mutex_unlock(struct k_mutex *mutex)
{
    ARG_UNUSED(mutex);

    return 0;
}

int64_t k_uptime_get(void)
{
    return harness_uptimeMilliseconds;
}

uint32_t k_cycle_get_32(void)
{
    return 0U;
}

uint32_t k_cyc_to_us_ceil32(uint32_t cycles)
{
    return cycles;
}

int k_msgq_put(struct k_msgq *queue, const void *message, k_timeout_t timeout)
{
    ARG_UNUSED(timeout);

    int result = -ENOMSG;

    if(queue->usedMessages < queue->maximumMessages)
    {
        const uint32_t writeIndex = ((queue->readIndex + queue->usedMessages) % queue->maximumMessages);

        (void)memcpy(&queue->buffer[writeIndex * queue->messageSize], message, queue->messageSize);
        queue->usedMessages++;
        result = 0;
    }

    return result;
}

int k_msgq_get(struct k_msgq *queue, void *message, k_timeout_t timeout)
{
    ARG_UNUSED(timeout);

    int result = -ENOMSG;

    if(queue->usedMessages > 0U)
    {
        (void)memcpy(message, &queue->buffer[queue->readIndex * queue->messageSize], queue->messageSize);
        queue->readIndex = ((queue->readIndex + 1U) % queue->maximumMessages);
        queue->usedMessages--;
        result = 0;
    }

    return result;
}

uint32_t k_msgq_num_free_get(struct k_msgq *queue)
{
    return (queue->maximumMessages - queue->usedMessages);
}

int k_poll(struct k_poll_event *events, int eventCount, k_timeout_t timeout)
{
    ARG_UNUSED(events);
    ARG_UNUSED(eventCount);
    ARG_UNUSED(timeout);

    return 0;
}

int k_poll_signal_raise(struct k_poll_signal *signal, int result)
{
    signal->signaled = 1U;
    signal->result = result;

    return 0;
}

void k_poll_signal_check(struct k_poll_signal *signal, unsigned int *signaled, int *result)
{
    *signaled = signal->signaled;
    *result = signal->result;
}

void k_poll_signal_reset(struct k_poll_signal *signal)
{
    signal->signaled = 0U;
}

enum i2s_result i2s_initialize(void)
{
    return I2S_RESULT_OK;
}

enum i2s_result i2s_start(void)
{
    return I2S_RESULT_OK;
}

enum i2s_result i2s_stop(void)
{
    return I2S_RESULT_OK;
}

enum i2s_result i2s_abort(void)
{
    return I2S_RESULT_OK;
}

enum i2s_result i2s_receiveBlock(int32_t **receivedFrames)
{
    *receivedFrames = NULL;

    return I2S_RESULT_MICROPHONE_FAILURE;
}

enum i2s_result i2s_releaseReceivedBlock(int32_t *receivedFrames)
{
    ARG_UNUSED(receivedFrames);

    return I2S_RESULT_OK;
}

enum i2s_result i2s_allocateTransmitBlock(int32_t **transmitFrames)
{
    *transmitFrames = NULL;

    return I2S_RESULT_OUTPUT_FAILURE;
}

enum i2s_result i2s_transmitBlock(int32_t *transmitFrames)
{
    ARG_UNUSED(transmitFrames);

    return I2S_RESULT_OK;
}

enum i2s_result i2s_getPoolUse(uint32_t *receivePoolHighestUse, uint32_t *transmitBlocksInDriver)
{
    *receivePoolHighestUse = 0U;
    *transmitBlocksInDriver = 0U;

    return I2S_RESULT_OK;
}

int physicalinterface_init(const struct physicalinterface_input_handlers *handlers)
{
    ARG_UNUSED(handlers);

    return 0;
}

void physicalinterface_showFeedback(enum feedback_code code)
{
    printf("show %s\n", harness_getFeedbackName(code));
}

void communication_setFeedbackHandler(communication_feedback_handler handler)
{
    ARG_UNUSED(handler);
}

int communication_postEvent(enum communication_event event)
{
    static const char *const eventNames[] = {
        [COMMUNICATION_EVENT_SETUP_REQUESTED] = "setup",
        [COMMUNICATION_EVENT_LISTENING_STARTED] = "listening_started",
        [COMMUNICATION_EVENT_LISTENING_STOPPED] = "listening_stopped",
    };

    printf("communication %s\n", eventNames[event]);

    return 0;
}

int communication_submitDelivery(const struct communication_delivery *delivery, k_timepoint_t deadline)
{
    ARG_UNUSED(deadline);

    printf("communication submit %s\n", (delivery->kind == COMMUNICATION_DELIVERY_HEART_RATE) ? "heart_rate" : "error_report");

    if(harness_submissionResult == 0)
    {
        harness_deliveryOutcome = COMMUNICATION_DELIVERY_PENDING;
    }

    return harness_submissionResult;
}

enum communication_delivery_outcome communication_getDeliveryOutcome(void)
{
    return harness_deliveryOutcome;
}

int communication_waitForWiFiStop(k_timeout_t timeout)
{
    ARG_UNUSED(timeout);

    return 0;
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static const char *harness_getFeedbackName(enum feedback_code code)
{
    static char number[16];
    const char *name = NULL;

    if((code >= FEEDBACK_NONE) && (code < FEEDBACK_CODE_COUNT))
    {
        name = harness_feedbackNames[code];
    }

    if(name == NULL)
    {
        (void)snprintf(number, sizeof(number), "%d", (int)code);
        name = number;
    }

    return name;
}

static void harness_printState(const char *step)
{
    printf("state %s %s %s\n", step, harness_stateNames[control_CurrentState], harness_getFeedbackName(control_ShownFeedback));
}

static void harness_printQueued(void)
{
    printf("queued %u\n", control_Events.usedMessages);
}

static void harness_printLatched(void)
{
    printf("latched");

    for(uint32_t index = 0U; index < control_ErrorLatch.errorCount; index++)
    {
        printf(" %s", harness_getFeedbackName(control_ErrorLatch.errors[index]));
    }

    printf("\n");
}

static void harness_wakeControl(const char *step)
{
    struct audio_command_message message;

    control_handleWakeUp();

    while(k_msgq_get(&audio_Commands, &message, K_NO_WAIT) == 0)
    {
        printf("command %s %u\n", ((message.command == AUDIO_COMMAND_START) ? "start" : "stop"), message.sessionIdentity);
    }

    harness_printState(step);
}

static void harness_setSwitch(enum physicalinterface_listening_filter filter)
{
    const struct physicalinterface_listening_filter_reading reading = {
        .filter = filter,
        .status = PHYSICALINTERFACE_INPUT_VALID,
        .timestampMilliseconds = harness_uptimeMilliseconds,
    };

    control_handleListeningFilter(&reading);
}

static void harness_setVolume(enum physicalinterface_input_status status)
{
    const struct physicalinterface_volume_reading reading = {
        .percent = ((status == PHYSICALINTERFACE_INPUT_VALID) ? 50U : PHYSICALINTERFACE_SAFE_VOLUME_PERCENT),
        .status = status,
        .timestampMilliseconds = harness_uptimeMilliseconds,
    };

    control_handleVolume(&reading);
}

static void harness_pressButton(const char *step)
{
    control_handleButton(PHYSICALINTERFACE_BUTTON_SHORT_PRESS, harness_uptimeMilliseconds);
    harness_wakeControl(step);
}

static void harness_reportAudio(enum audio_event event, const char *step)
{
    control_handleAudioEvent(event, FEEDBACK_NONE);
    harness_wakeControl(step);
}

static void harness_publishMinimumLength(uint32_t sessionIdentity)
{
    const struct audio_bpm_reports reports = {
        .hasMinimumLength = true,
        .minimumLengthSessionIdentity = sessionIdentity,
    };

    audio_publishBpmReports(&reports);
}

static void harness_publishOutcome(uint32_t sessionIdentity, enum audio_session_outcome_kind kind)
{
    const bool isValid = (kind == AUDIO_SESSION_OUTCOME_VALID);
    const struct audio_bpm_reports reports = {
        .hasOutcome = true,
        .outcome = {
            .sessionIdentity = sessionIdentity,
            .kind = kind,
            .beatsPerMinute = (isValid ? HARNESS_HEART_RATE_BPM : 0.0f),
            .reason = ((kind == AUDIO_SESSION_OUTCOME_INVALID) ? BPM_REASON_WEAK_REPEAT : BPM_REASON_NONE),
            .sessionLengthSamples = HARNESS_SESSION_LENGTH_SAMPLES,
            .coveredSamples = (isValid ? HARNESS_SESSION_LENGTH_SAMPLES : 0U),
        },
    };

    audio_publishBpmReports(&reports);
}

static void harness_postValidityUpdate(uint32_t sessionIdentity)
{
    const struct audio_bpm_reports reports = {
        .hasValidityUpdate = true,
        .validityUpdate = {
            .sessionIdentity = sessionIdentity,
            .accepted = true,
            .beatsPerMinute = HARNESS_HEART_RATE_BPM,
            .reason = BPM_REASON_NONE,
        },
    };

    audio_publishBpmReports(&reports);
}

static void harness_boot(void)
{
    control_init();
    harness_setSwitch(PHYSICALINTERFACE_LISTENING_FILTER_RAW);
    harness_setVolume(PHYSICALINTERFACE_INPUT_VALID);
    control_completeStartup();
    harness_wakeControl("boot");
}

static void harness_listenUntilAnalysing(void)
{
    harness_pressButton("start");
    harness_reportAudio(AUDIO_EVENT_STARTED, "started");
    harness_publishMinimumLength(control_SessionIdentity);
    harness_wakeControl("minimum");
    harness_pressButton("stop");
    harness_reportAudio(AUDIO_EVENT_STOPPED, "stopped");
}

static void harness_runOutcomeAfterStopped(void)
{
    harness_listenUntilAnalysing();
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("outcome");
}

static void harness_runOutcomeBeforeStopped(void)
{
    harness_pressButton("start");
    harness_reportAudio(AUDIO_EVENT_STARTED, "started");
    harness_publishMinimumLength(control_SessionIdentity);
    harness_wakeControl("minimum");
    harness_pressButton("stop");
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("outcome");
    harness_reportAudio(AUDIO_EVENT_STOPPED, "stopped");
}

static void harness_runStartWhileAnalysing(void)
{
    harness_listenUntilAnalysing();
    harness_pressButton("press");
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("outcome");
}

static void harness_runFullQueue(void)
{
    harness_listenUntilAnalysing();

    for(uint32_t repeat = 0U; repeat < HARNESS_VALIDITY_UPDATE_REPEATS; repeat++)
    {
        harness_postValidityUpdate(control_SessionIdentity);
    }

    harness_printQueued();
    control_handleAudioEvent(AUDIO_EVENT_STARTED, FEEDBACK_NONE);
    control_handleAudioEvent(AUDIO_EVENT_STARTED, FEEDBACK_NONE);
    harness_printQueued();
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("outcome");
}

static void harness_runValidityUpdateWhileLocked(void)
{
    const struct audio_bpm_reports reports = {
        .hasValidityUpdate = true,
        .validityUpdate = {
            .sessionIdentity = 1U,
            .accepted = true,
            .beatsPerMinute = HARNESS_HEART_RATE_BPM,
            .reason = BPM_REASON_NONE,
        },
        .hasMinimumLength = true,
        .minimumLengthSessionIdentity = 1U,
    };

    harness_pressButton("start");
    harness_reportAudio(AUDIO_EVENT_STARTED, "started");
    harness_heldMutex = &control_InputEventLock;
    audio_publishBpmReports(&reports);
    harness_heldMutex = NULL;
    harness_printQueued();
    harness_wakeControl("minimum");
}

static void harness_runHaltingFaultDuringAnalysing(void)
{
    harness_listenUntilAnalysing();
    control_handleWiFiFeedback(FEEDBACK_JOIN_FAILURE);
    harness_wakeControl("wifi_error");
    harness_setVolume(PHYSICALINTERFACE_INPUT_FAILED);
    harness_wakeControl("volume_failure");
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_INVALID);
    harness_wakeControl("outcome");
    printf("outcome slot %d\n", audio_HasSessionOutcome ? 1 : 0);
    harness_printLatched();
}

static void harness_runHaltingFaultWithOutcome(void)
{
    harness_listenUntilAnalysing();
    harness_setVolume(PHYSICALINTERFACE_INPUT_FAILED);
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_INVALID);
    harness_wakeControl("outcome");
    harness_printLatched();
}

static void harness_runSecondStartIgnoresStaleReports(void)
{
    harness_listenUntilAnalysing();
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("first_outcome");

    const uint32_t firstSessionIdentity = control_SessionIdentity;

    harness_pressButton("second_start");
    harness_reportAudio(AUDIO_EVENT_STARTED, "second_started");
    harness_publishMinimumLength(firstSessionIdentity);
    harness_publishOutcome(firstSessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("stale_reports");
    harness_pressButton("second_stop");
    harness_reportAudio(AUDIO_EVENT_STOPPED, "second_stopped");
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_CANCELLED);
    harness_wakeControl("second_outcome");
}

static void harness_runSwitchChangeAtStart(void)
{
    harness_armedSwitchFilter = PHYSICALINTERFACE_LISTENING_FILTER_MURMUR;
    harness_isSwitchChangeArmed = true;
    harness_pressButton("start");
    printf("path %d\n", (int)atomic_get(&audio_RequestedPath));
}

static void harness_sendUntilSending(void)
{
    harness_submissionResult = 0;
    harness_listenUntilAnalysing();
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("sending");
}

static void harness_runReceiptBeforeStart(void)
{
    harness_sendUntilSending();
    harness_deliveryOutcome = COMMUNICATION_DELIVERY_DELIVERED;
    harness_pressButton("press");
    harness_printLatched();
}

static void harness_runFailureBeforeStart(void)
{
    harness_sendUntilSending();
    harness_deliveryOutcome = COMMUNICATION_DELIVERY_FAILED;
    harness_pressButton("press");
    harness_printLatched();
}

static void harness_runStartWhileSending(void)
{
    harness_sendUntilSending();
    harness_pressButton("press");
    harness_reportAudio(AUDIO_EVENT_STARTED, "second_started");
    harness_deliveryOutcome = COMMUNICATION_DELIVERY_FAILED;
    harness_wakeControl("cancelled");
    harness_printLatched();
    harness_publishMinimumLength(control_SessionIdentity);
    harness_wakeControl("second_minimum");
    harness_pressButton("second_stop");
    harness_reportAudio(AUDIO_EVENT_STOPPED, "second_stopped");
    harness_publishOutcome(control_SessionIdentity, AUDIO_SESSION_OUTCOME_VALID);
    harness_wakeControl("second_outcome");
}

static void harness_runErrorLatchedWhileSending(void)
{
    harness_sendUntilSending();
    control_handleWiFiFeedback(FEEDBACK_JOIN_FAILURE);
    harness_wakeControl("wifi_error");
    harness_deliveryOutcome = COMMUNICATION_DELIVERY_DELIVERED;
    harness_wakeControl("delivered");
    harness_printLatched();
}
