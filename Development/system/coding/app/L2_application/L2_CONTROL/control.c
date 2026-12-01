/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_CONTROL
 * @{
 * @file
 * Implementation of the L2_CONTROL module.
 *
 * Parameters: P10 and P11 in design/cross-module.md, P22 in
 * design/FEEDBACK/parameters.md, and P13 and P23 in design/COMMUNICATION/parameters.md.
 */

/***********************************************************************/
/* INCLUDES                                                            */
/***********************************************************************/

#include "control.h"
#include "control_delivery_policy.h"
#include "control_error_policy.h"

#include <errno.h>
#include <stdbool.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/clock.h>

#include "audio.h"
#include "communication.h"
#include "feedback.h"
#include "physicalinterface.h"

/***********************************************************************/
/* DEFINES                                                             */
/***********************************************************************/

#define CONTROL_LAMP_TEST_MINIMUM_MILLISECONDS     1000  /**< P22: startup lamp test at least 1 s. */
#define CONTROL_QUICK_FLASHES_MILLISECONDS         1500  /**< P22: three quick flashes at 2 Hz. */
#define CONTROL_ACKNOWLEDGEMENT_FLASH_MILLISECONDS 1000  /**< P22: long flash of 1 s after an acknowledgement. */
#define CONTROL_WIFI_STOP_WAIT_MILLISECONDS        5000  /**< P23: Wi-Fi cleanup is capped at 5 s. */
#define CONTROL_DELIVERY_DEADLINE_MILLISECONDS     10000 /**< P13: one deadline from Stop for all delivery attempts and the cancellation. */

/** The control thread checks the input readings at least this often; within the P10 status budget of 500 ms. */
#define CONTROL_INPUT_CHECK_MILLISECONDS 100

/** No valid switch position for this long while listening is CONTROL_INPUT_FAILURE. */
#define CONTROL_SWITCH_FAILURE_MILLISECONDS 1000

/** Wait before the startup completion is posted again, if the queue had no free slot. */
#define CONTROL_STARTUP_RETRY_MILLISECONDS 10

#define CONTROL_THREAD_STACK_SIZE  (2048) /**< Stack size of the control thread. */
#define CONTROL_THREAD_PRIORITY    (5)    /**< Preemptive priority of the control thread. */
#define CONTROL_EVENT_QUEUE_LENGTH (16)   /**< P11: 16 control events. */

/** Queue slots that input events leave free: one stream reports started and then stopped or a fault, and a lost report would leave the state wrong. */
#define CONTROL_AUDIO_EVENT_RESERVE (2U)

/***********************************************************************/
/* TYPES                                                               */
/***********************************************************************/

/** Workflow state; only the control thread changes it. */
enum control_state
{
    CONTROL_STATE_STARTUP,   /**< Until the lamp test has ended. */
    CONTROL_STATE_IDLE,      /**< Audio stopped; Wi-Fi work allowed. */
    CONTROL_STATE_STARTING,  /**< Start sent to L2_AUDIO; waiting for its report. */
    CONTROL_STATE_LISTENING, /**< Microphone to DAC. */
    CONTROL_STATE_STOPPING,  /**< Stop sent to L2_AUDIO; waiting for its report. */
    CONTROL_STATE_ANALYSING, /**< Audio stopped; waiting for the session outcome of the BPM worker; Start is Busy. */
    CONTROL_STATE_SENDING,   /**< The result or the error report is handed to L2_COMMUNICATION; Start cancels its delivery. */
    CONTROL_STATE_HALTED,    /**< Restart-required error in effect; every input is dropped. */
};

/** Input of the control thread. */
enum control_event_type
{
    CONTROL_EVENT_BUTTON_SHORT_PRESS,
    CONTROL_EVENT_BUTTON_LONG_PRESS,
    CONTROL_EVENT_AUDIO_STARTED,
    CONTROL_EVENT_AUDIO_STOPPED,
    CONTROL_EVENT_AUDIO_FAULT,
    CONTROL_EVENT_WIFI_FEEDBACK,
    CONTROL_EVENT_STARTUP_COMPLETED,
    CONTROL_EVENT_VALIDITY_UPDATE,
};

/** One entry of the control event queue. */
struct control_event
{
    enum control_event_type type;
    enum feedback_code code;                     /**< Catalogue code for CONTROL_EVENT_AUDIO_FAULT and CONTROL_EVENT_WIFI_FEEDBACK, otherwise FEEDBACK_NONE. */
    struct audio_validity_update validityUpdate; /**< Window decision for CONTROL_EVENT_VALIDITY_UPDATE. */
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

static k_timepoint_t control_lampTestEnd;
static enum feedback_code control_initialAudioFault = FEEDBACK_NONE; /**< Set before the control thread starts; afterwards only read by it. */

/* Only the control thread uses these after control_init(). */
static enum control_state control_currentState;
static struct control_error_latch control_errorLatch;
static enum feedback_code control_wifiIndication = FEEDBACK_NONE;     /**< Wi-Fi status shown in Idle; NONE shows IDLE. */
static enum feedback_code control_quickFlashFeedback = FEEDBACK_NONE; /**< Shown with three quick flashes in Idle until control_quickFlashesEnd; NONE when none run. */
static k_timepoint_t control_quickFlashesEnd;
static k_timepoint_t control_acknowledgementFlashEnd;            /**< Until then the next error is not shown yet, so a press must not acknowledge it. */
static enum feedback_code control_shownFeedback = FEEDBACK_NONE; /**< Last row passed to L1_PHYSICALINTERFACE, overlays excluded. */

static struct k_spinlock control_inputLock; /**< Protects the readings that the input handlers store on the system work queue. */
static struct physicalinterface_listening_filter_reading control_switchReading = {
    .filter = PHYSICALINTERFACE_SAFE_LISTENING_FILTER,
    .status = PHYSICALINTERFACE_INPUT_FAILED,
    .timestampMilliseconds = 0,
};
static bool control_isVolumeFailed;

/* Only the control thread uses these after control_init(). */
static uint32_t control_sessionIdentity;    /**< Identity of the current or last session; a new Start counts it up. */
static bool control_isMinimumLengthReached; /**< The current session reached the minimum length (P05). */
static bool control_hasSessionOutcome;      /**< control_sessionOutcome holds the outcome of the current session. */
static struct audio_session_outcome control_sessionOutcome;
static uint64_t control_sessionEndMonotonicMicroseconds; /**< Kernel timestamp of the accepted Stop: the measurement end of the result. */
static k_timepoint_t control_deliveryDeadline;           /**< P13 deadline of the result of the current session, counted from Stop. */
static bool control_isDeliveryAwaited;                   /**< A delivery job was admitted and its outcome is not taken yet. */

/** Raised by the BPM worker when a minimum-length report or an outcome waits in its slot. */
static struct k_poll_signal control_reportSignal = K_POLL_SIGNAL_INITIALIZER(control_reportSignal);

K_MUTEX_DEFINE(control_inputEventLock); /**< Makes the free-slot check and the put of an input event one step. */

K_THREAD_STACK_DEFINE(control_stack, CONTROL_THREAD_STACK_SIZE);
K_MSGQ_DEFINE(control_events, sizeof(struct control_event), CONTROL_EVENT_QUEUE_LENGTH, 4);

static struct k_thread control_threadData;

/***********************************************************************/
/* LOCAL FUNCTION PROTOTYPES                                           */
/***********************************************************************/

/**
 * @brief Queue a debounced Start/Stop button event for the control thread.
 *
 * @param[in] event Button event from L1_PHYSICALINTERFACE.
 * @param[in] timestampMilliseconds Uptime at which L1_PHYSICALINTERFACE recognized the event.
 */
static void control_handleButton(enum physicalinterface_button_event event, int64_t timestampMilliseconds);

/**
 * @brief Keep the last stable Raw/Murmur/BPM switch reading and pass a valid position to L2_AUDIO.
 *
 * A reading without a valid position keeps the last listening path.
 *
 * @param[in] reading Switch reading from L1_PHYSICALINTERFACE.
 */
static void control_handleListeningFilter(const struct physicalinterface_listening_filter_reading *reading);

/**
 * @brief Pass the volume to L2_AUDIO and keep a potentiometer failure for the control thread.
 *
 * @param[in] reading Volume reading from L1_PHYSICALINTERFACE.
 */
static void control_handleVolume(const struct physicalinterface_volume_reading *reading);

/**
 * @brief Queue a report of the audio thread for the control thread.
 *
 * @param[in] event Report from L2_AUDIO.
 * @param[in] fault Catalogue code of the failed link for AUDIO_EVENT_FAULT.
 */
static void control_handleAudioEvent(enum audio_event event, enum feedback_code fault);

/**
 * @brief Queue Wi-Fi workflow feedback of the communication thread for the control thread.
 *
 * @param[in] code Catalogue code from L2_COMMUNICATION.
 */
static void control_handleWiFiFeedback(enum feedback_code code);

/**
 * @brief Queue a validity update of the BPM worker without waiting; dropped when the queue is full or another poster holds its lock.
 *
 * @param[in] update Decision on one analysis window.
 */
static void control_handleValidityUpdate(const struct audio_validity_update *update);

/**
 * @brief Raise the control signal; called by the BPM worker after it filled a report slot.
 */
static void control_raiseReportSignal(void);

/**
 * @brief Take the minimum-length report and the outcome out of their slots and act on those of the current session.
 */
static void control_takeBpmReports(void);

/**
 * @brief After Stop: discard the session for a latched halting error, otherwise wait for the outcome in Analysing.
 */
static void control_enterAnalysing(void);

/**
 * @brief End Analysing with the outcome: hand a result or an error report to L2_COMMUNICATION and wait in Sending,
 * otherwise return to Idle; latch MEASUREMENT_INVALID for an invalid result and DELIVERY_NOT_POSSIBLE for a refused delivery.
 */
static void control_finishSession(void);

/**
 * @brief Take the outcome of the delivery job once it has ended: leave Sending, show the receipt or latch its error.
 *
 * After Start cancelled the job, only its error is latched; the indication waits until audio has stopped.
 */
static void control_checkDelivery(void);

/**
 * @brief Listening path of a switch position.
 *
 * @param[in] filter Switch position.
 *
 * @return Listening path of L2_AUDIO.
 */
static enum audio_listening_path control_getListeningPath(enum physicalinterface_listening_filter filter);

/**
 * @brief Queue an input event without waiting for a slot, leaving CONTROL_AUDIO_EVENT_RESERVE slots free.
 *
 * @param[in] event Event to queue.
 * @param[in] lockTimeout How long to wait for another poster to finish its post.
 *
 * @return True if the event was queued.
 */
static bool control_postInputEvent(const struct control_event *event, k_timeout_t lockTimeout);

/**
 * @brief Queue a report of L2_AUDIO without waiting; it may use the reserved slots.
 *
 * @param[in] event Event to queue.
 */
static void control_postEvent(const struct control_event *event);

/**
 * @brief Take events from the queue and dispatch them in arrival order; check the inputs and timers in between.
 *
 * @param[in] first Unused.
 * @param[in] second Unused.
 * @param[in] third Unused.
 */
static void control_thread(void *first, void *second, void *third);

/**
 * @brief Dispatch one queued event, check the inputs, take the BPM reports and check the quick flashes.
 *
 * The inputs are checked before the reports, so a halting input error discards an outcome that arrives in the same pass.
 */
static void control_handleWakeUp(void);

/**
 * @brief Act on one event in the current state.
 *
 * @param[in] event Event from the queue.
 */
static void control_dispatch(const struct control_event *event);

/**
 * @brief Acknowledge the error shown, reject the press, drop it while halted, or pass it to the workflow.
 */
static void control_handleShortPress(void);

/**
 * @brief Start in Idle, Stop while listening; otherwise reject, which shows Busy while Analysing.
 */
static void control_handleWorkflowShortPress(void);

/**
 * @brief Request Wi-Fi setup in Idle; drop the hold while halted; otherwise reject.
 */
static void control_handleLongPress(void);

/**
 * @brief Check the switch, stop the Wi-Fi work, then send Start to L2_AUDIO.
 *
 * Without a valid switch position CONTROL_INPUT_FAILURE is latched and audio stays stopped.
 * Blocks the control thread until Wi-Fi work has stopped, at most the P23 cleanup cap.
 */
static void control_startListening(void);

/**
 * @brief Allow Wi-Fi work again after listening, then enter Idle.
 */
static void control_returnToIdle(void);

/**
 * @brief Enter Idle, or Halted if a latched error halts the device, and show the indication.
 */
static void control_enterIdle(void);

/**
 * @brief End the startup: latch a failed audio initialization and enter Idle.
 */
static void control_finishStartup(void);

/**
 * @brief Latch an error and apply its effect, unless it is already latched.
 *
 * @param[in] code Catalogue error.
 * @param[in] cause Short description for the serial log.
 */
static void control_raiseError(enum feedback_code code, const char *cause);

/**
 * @brief Halt the device if the latched errors require it now, then show the indication.
 *
 * In Analysing a halting error discards the session and its outcome at once.
 */
static void control_applyErrorEffects(void);

/**
 * @brief List every latched error and the error shown on the serial log.
 */
static void control_logLatchedErrors(void);

/**
 * @brief Act on Wi-Fi workflow feedback: latch an error or keep the Wi-Fi status for Idle.
 *
 * @param[in] code Catalogue code from L2_COMMUNICATION.
 */
static void control_applyWiFiFeedback(enum feedback_code code);

/**
 * @brief Latch CONTROL_INPUT_FAILURE for a failed potentiometer or for a switch without a valid position while listening.
 */
static void control_checkInputs(void);

/**
 * @brief Show a status with three quick flashes in Idle.
 *
 * @param[in] status FEEDBACK_WIFI_CONNECTED or FEEDBACK_DELIVERY_RECEIVED.
 */
static void control_startQuickFlashes(enum feedback_code status);

/**
 * @brief Show the Idle indication again once the quick flashes have ended.
 */
static void control_checkQuickFlashes(void);

/**
 * @brief Read the last stable switch reading.
 *
 * @return Copy of the reading.
 */
static struct physicalinterface_listening_filter_reading control_getSwitchReading(void);

/**
 * @brief Tell whether error indications wait: during startup, while audio is started and while the outcome is awaited.
 *
 * @return True in Startup, Starting, Listening, Stopping and Analysing.
 */
static bool control_isIndicationDeferred(void);

/**
 * @brief Status of the current state.
 *
 * @return Catalogue status to show when no error is shown.
 */
static enum feedback_code control_getStatusFeedback(void);

/**
 * @brief Show the code that the latch and the state select, if it changed.
 */
static void control_updateIndication(void);

/***********************************************************************/
/* MACROS                                                              */
/***********************************************************************/

LOG_MODULE_REGISTER(control, LOG_LEVEL_INF);

/***********************************************************************/
/* GLOBAL FUNCTIONS                                                    */
/***********************************************************************/

void control_init(void)
{
    control_lampTestEnd = sys_timepoint_calc(K_MSEC(CONTROL_LAMP_TEST_MINIMUM_MILLISECONDS));
    control_resetErrorLatch(&control_errorLatch);

    const struct physicalinterface_input_handlers inputHandlers = {
        .button = control_handleButton,
        .listeningFilter = control_handleListeningFilter,
        .volume = control_handleVolume,
    };
    const int initializationResult = physicalinterface_init(&inputHandlers);

    if(initializationResult != 0)
    {
        LOG_WRN("Continuing with incomplete physical interface");
    }

    control_updateIndication();
    communication_setFeedbackHandler(control_handleWiFiFeedback);

    const struct audio_handlers audioHandlers = {
        .event = control_handleAudioEvent,
        .validityUpdate = control_handleValidityUpdate,
        .reportSignal = control_raiseReportSignal,
    };

    control_initialAudioFault = audio_init(&audioHandlers);

    (void)k_thread_create(&control_threadData,
                          control_stack,
                          K_THREAD_STACK_SIZEOF(control_stack),
                          control_thread,
                          NULL,
                          NULL,
                          NULL,
                          CONTROL_THREAD_PRIORITY,
                          0,
                          K_FOREVER);

    (void)k_thread_name_set(&control_threadData, "control");
    k_thread_start(&control_threadData);
}

void control_completeStartup(void)
{
    const struct control_event event = {
        .type = CONTROL_EVENT_STARTUP_COMPLETED,
        .code = FEEDBACK_NONE,
    };

    (void)k_sleep(sys_timepoint_timeout(control_lampTestEnd));

    bool isPosted = control_postInputEvent(&event, K_FOREVER);

    while(!isPosted)
    {
        (void)k_sleep(K_MSEC(CONTROL_STARTUP_RETRY_MILLISECONDS));

        isPosted = control_postInputEvent(&event, K_FOREVER);
    }
}

/***********************************************************************/
/* LOCAL FUNCTIONS                                                     */
/***********************************************************************/

static void control_handleButton(enum physicalinterface_button_event event, int64_t timestampMilliseconds)
{
    ARG_UNUSED(timestampMilliseconds);

    struct control_event controlEvent = {
        .type = ((event == PHYSICALINTERFACE_BUTTON_LONG_PRESS) ? CONTROL_EVENT_BUTTON_LONG_PRESS : CONTROL_EVENT_BUTTON_SHORT_PRESS),
        .code = FEEDBACK_NONE,
    };
    const bool isPosted = control_postInputEvent(&controlEvent, K_FOREVER);

    if(!isPosted)
    {
        LOG_WRN("Button event rejected: control queue full");
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
    }
}

static void control_handleListeningFilter(const struct physicalinterface_listening_filter_reading *reading)
{
    static const char *const filterNames[] = {
        [PHYSICALINTERFACE_LISTENING_FILTER_RAW] = "Raw",
        [PHYSICALINTERFACE_LISTENING_FILTER_MURMUR] = "Murmur",
        [PHYSICALINTERFACE_LISTENING_FILTER_BPM] = "BPM",
    };

    k_spinlock_key_t key = k_spin_lock(&control_inputLock);
    control_switchReading = *reading;
    k_spin_unlock(&control_inputLock, key);

    if(reading->status == PHYSICALINTERFACE_INPUT_VALID)
    {
        audio_setListeningPath(control_getListeningPath(reading->filter));
        LOG_INF("Listening filter switch: %s", filterNames[reading->filter]);
    }
    else
    {
        LOG_WRN("Listening filter switch has no valid position");
    }
}

static void control_handleVolume(const struct physicalinterface_volume_reading *reading)
{
    uint8_t volumePercent = ((reading->status == PHYSICALINTERFACE_INPUT_VALID) ? reading->percent : PHYSICALINTERFACE_SAFE_VOLUME_PERCENT);

    audio_setVolume(volumePercent);

    k_spinlock_key_t key = k_spin_lock(&control_inputLock);
    control_isVolumeFailed = (control_isVolumeFailed || (reading->status == PHYSICALINTERFACE_INPUT_FAILED));
    k_spin_unlock(&control_inputLock, key);

    if(reading->status == PHYSICALINTERFACE_INPUT_VALID)
    {
        LOG_DBG("Volume: %u %%", volumePercent);
    }
    else if(reading->status == PHYSICALINTERFACE_INPUT_ABSENT)
    {
        LOG_INF("Volume potentiometer absent; volume %u %%", volumePercent);
    }
    else
    {
        LOG_WRN("Volume potentiometer reading failed; volume %u %%", volumePercent);
    }
}

static void control_handleAudioEvent(enum audio_event event, enum feedback_code fault)
{
    struct control_event controlEvent = {
        .type = CONTROL_EVENT_AUDIO_FAULT,
        .code = fault,
    };

    if(event == AUDIO_EVENT_STARTED)
    {
        controlEvent.type = CONTROL_EVENT_AUDIO_STARTED;
    }
    else if(event == AUDIO_EVENT_STOPPED)
    {
        controlEvent.type = CONTROL_EVENT_AUDIO_STOPPED;
    }
    else
    {
        controlEvent.type = CONTROL_EVENT_AUDIO_FAULT;
    }

    control_postEvent(&controlEvent);
}

static void control_handleWiFiFeedback(enum feedback_code code)
{
    struct control_event controlEvent = {
        .type = CONTROL_EVENT_WIFI_FEEDBACK,
        .code = code,
    };
    const bool isPosted = control_postInputEvent(&controlEvent, K_FOREVER);

    if(!isPosted)
    {
        LOG_ERR("Wi-Fi feedback %d lost: control queue full", code);
    }
}

static void control_handleValidityUpdate(const struct audio_validity_update *update)
{
    const struct control_event controlEvent = {
        .type = CONTROL_EVENT_VALIDITY_UPDATE,
        .code = FEEDBACK_NONE,
        .validityUpdate = *update,
    };
    const bool isPosted = control_postInputEvent(&controlEvent, K_NO_WAIT);

    if(!isPosted)
    {
        LOG_DBG("Validity update dropped: control queue full or busy");
    }
}

static void control_raiseReportSignal(void)
{
    (void)k_poll_signal_raise(&control_reportSignal, 0);
}

static bool control_postInputEvent(const struct control_event *event, k_timeout_t lockTimeout)
{
    bool isPosted = false;
    const bool isLocked = (k_mutex_lock(&control_inputEventLock, lockTimeout) == 0);

    if(isLocked)
    {
        const uint32_t freeSlotCount = k_msgq_num_free_get(&control_events);

        if(freeSlotCount > CONTROL_AUDIO_EVENT_RESERVE)
        {
            isPosted = (k_msgq_put(&control_events, event, K_NO_WAIT) == 0);
        }

        (void)k_mutex_unlock(&control_inputEventLock);
    }

    return isPosted;
}

static void control_postEvent(const struct control_event *event)
{
    const bool isQueued = (k_msgq_put(&control_events, event, K_NO_WAIT) == 0);

    if(!isQueued)
    {
        LOG_ERR("Control event %d lost: queue full", event->type);
    }
}

static void control_thread(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);

    struct k_poll_event pollEvents[] = {
        K_POLL_EVENT_STATIC_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &control_events, 0),
        K_POLL_EVENT_STATIC_INITIALIZER(K_POLL_TYPE_SIGNAL, K_POLL_MODE_NOTIFY_ONLY, &control_reportSignal, 0),
    };

    for(;;)
    {
        pollEvents[0].state = K_POLL_STATE_NOT_READY;
        pollEvents[1].state = K_POLL_STATE_NOT_READY;
        (void)k_poll(pollEvents, ARRAY_SIZE(pollEvents), K_MSEC(CONTROL_INPUT_CHECK_MILLISECONDS));

        control_handleWakeUp();
    }
}

static void control_handleWakeUp(void)
{
    struct control_event event;
    unsigned int isReportSignalled = 0U;
    int reportSignalResult = 0;
    const bool isEventReceived = (k_msgq_get(&control_events, &event, K_NO_WAIT) == 0);

    if(isEventReceived)
    {
        control_dispatch(&event);
    }

    control_checkInputs();
    k_poll_signal_check(&control_reportSignal, &isReportSignalled, &reportSignalResult);

    if(isReportSignalled != 0U)
    {
        /* Reset before the slots are read, so a report that arrives meanwhile raises the signal again. */
        k_poll_signal_reset(&control_reportSignal);
        control_takeBpmReports();
    }

    control_checkDelivery();
    control_checkQuickFlashes();
}

static void control_dispatch(const struct control_event *event)
{
    switch(event->type)
    {
    case CONTROL_EVENT_BUTTON_SHORT_PRESS:
        control_handleShortPress();
        break;

    case CONTROL_EVENT_BUTTON_LONG_PRESS:
        control_handleLongPress();
        break;

    case CONTROL_EVENT_AUDIO_STARTED:
        if(control_currentState == CONTROL_STATE_STARTING)
        {
            LOG_INF("Listening");
            control_currentState = CONTROL_STATE_LISTENING;
            control_updateIndication();
        }

        break;

    case CONTROL_EVENT_AUDIO_STOPPED:
        if(control_currentState == CONTROL_STATE_STOPPING)
        {
            control_enterAnalysing();
        }

        break;

    case CONTROL_EVENT_VALIDITY_UPDATE:
        if(event->validityUpdate.sessionIdentity == control_sessionIdentity)
        {
            LOG_DBG("Window %s: %d tenths of a BPM, reason %d",
                    (event->validityUpdate.accepted ? "accepted" : "rejected"),
                    (int)((event->validityUpdate.beatsPerMinute * 10.0f) + 0.5f),
                    event->validityUpdate.reason);
        }

        break;

    case CONTROL_EVENT_AUDIO_FAULT:
        control_raiseError(event->code, "Audio fault; restart required");
        break;

    case CONTROL_EVENT_WIFI_FEEDBACK:
        control_applyWiFiFeedback(event->code);
        break;

    case CONTROL_EVENT_STARTUP_COMPLETED:
        control_finishStartup();
        break;

    default:
        break;
    }
}

static void control_handleShortPress(void)
{
    enum feedback_code shownError = control_getShownError(&control_errorLatch);
    const enum control_press_action pressAction = control_decideShortPress(&control_errorLatch, control_isIndicationDeferred());
    bool isAcknowledgementFlashEnded = false;

    switch(pressAction)
    {
    case CONTROL_PRESS_ACKNOWLEDGE:
        isAcknowledgementFlashEnded = sys_timepoint_expired(control_acknowledgementFlashEnd);

        if(isAcknowledgementFlashEnded)
        {
            (void)control_acknowledgeShownError(&control_errorLatch);
            LOG_INF("Error %d acknowledged", shownError);
            control_logLatchedErrors();

            physicalinterface_showFeedback(FEEDBACK_ERROR_ACKNOWLEDGED);
            control_shownFeedback = FEEDBACK_ERROR_ACKNOWLEDGED;
            control_acknowledgementFlashEnd = sys_timepoint_calc(K_MSEC(CONTROL_ACKNOWLEDGEMENT_FLASH_MILLISECONDS));
            control_updateIndication();
        }
        else
        {
            LOG_INF("Button press dropped: error %d is not shown yet", shownError);
        }
        break;

    case CONTROL_PRESS_REJECT:
        LOG_INF("Start blocked until the latched errors are acknowledged");
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        break;

    case CONTROL_PRESS_WORKFLOW:
        control_handleWorkflowShortPress();
        break;

    case CONTROL_PRESS_IGNORE:
    default:
        LOG_DBG("Button press dropped: halted until restart");
        break;
    }
}

static void control_handleWorkflowShortPress(void)
{
    bool isStopAccepted = false;

    switch(control_currentState)
    {
    case CONTROL_STATE_IDLE:
        control_startListening();
        break;

    case CONTROL_STATE_LISTENING:
        isStopAccepted = (audio_postCommand(AUDIO_COMMAND_STOP, control_sessionIdentity) == 0);

        if(isStopAccepted)
        {
            control_sessionEndMonotonicMicroseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
            control_deliveryDeadline = sys_timepoint_calc(K_MSEC(CONTROL_DELIVERY_DEADLINE_MILLISECONDS));
            control_currentState = CONTROL_STATE_STOPPING;
            control_updateIndication();
        }
        else
        {
            LOG_ERR("AUDIO did not accept Stop");
        }

        break;

    case CONTROL_STATE_SENDING:
        /* An outcome published before this press ends the job with its receipt or error, not as a cancellation. */
        control_checkDelivery();

        if(control_currentState == CONTROL_STATE_SENDING)
        {
            LOG_INF("Start during sending: cancelling the delivery");
        }

        control_startListening();
        break;

    default:
        LOG_INF("Button press in state %d rejected; busy", control_currentState);
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        break;
    }
}

static void control_handleLongPress(void)
{
    const enum control_press_action pressAction = control_decideLongPress(&control_errorLatch, control_isIndicationDeferred());

    if(pressAction == CONTROL_PRESS_IGNORE)
    {
        LOG_DBG("Button hold dropped: halted until restart");
    }
    else if(control_currentState != CONTROL_STATE_IDLE)
    {
        LOG_INF("Button hold outside Idle rejected");
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
    }
    else
    {
        LOG_INF("Button hold in Idle: requesting Wi-Fi setup");

        const bool isSetupRequestAccepted = (communication_postEvent(COMMUNICATION_EVENT_SETUP_REQUESTED) == 0);

        if(!isSetupRequestAccepted)
        {
            LOG_WRN("Wi-Fi setup request was not accepted");
        }
        else
        {
            physicalinterface_showFeedback(FEEDBACK_BUTTON_HOLD_ACKNOWLEDGED);
        }
    }
}

static void control_startListening(void)
{
    struct physicalinterface_listening_filter_reading switchReading = control_getSwitchReading();

    if(switchReading.status != PHYSICALINTERFACE_INPUT_VALID)
    {
        control_raiseError(FEEDBACK_CONTROL_INPUT_FAILURE, "No valid listening filter switch position at Start");
    }
    else
    {
        control_sessionIdentity++;
        control_isMinimumLengthReached = false;
        control_hasSessionOutcome = false;
        control_currentState = CONTROL_STATE_STARTING;
        control_quickFlashFeedback = FEEDBACK_NONE;
        (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STARTED);

        const bool isWiFiStopped = (communication_waitForWiFiStop(K_MSEC(CONTROL_WIFI_STOP_WAIT_MILLISECONDS)) == 0);
        bool isStartAccepted = false;

        if(isWiFiStopped)
        {
            isStartAccepted = (audio_postCommand(AUDIO_COMMAND_START, control_sessionIdentity) == 0);
        }

        if(!isWiFiStopped)
        {
            LOG_WRN("Wi-Fi work did not stop in time; audio stays stopped");
            control_returnToIdle();
            physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        }
        else if(!isStartAccepted)
        {
            LOG_ERR("AUDIO did not accept Start");
            control_returnToIdle();
            physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        }
        else
        {
            LOG_INF("Start sent to AUDIO");
        }
    }
}

static void control_returnToIdle(void)
{
    (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);
    control_enterIdle();
}

static void control_enterIdle(void)
{
    const bool isHalted = control_isHalted(&control_errorLatch);

    if(isHalted)
    {
        if(control_currentState != CONTROL_STATE_HALTED)
        {
            LOG_ERR("Halted: every input is blocked until restart");
        }

        control_currentState = CONTROL_STATE_HALTED;
    }
    else
    {
        control_currentState = CONTROL_STATE_IDLE;
    }

    control_updateIndication();
}

static void control_finishStartup(void)
{
    if(control_initialAudioFault != FEEDBACK_NONE)
    {
        control_raiseError(control_initialAudioFault, "Audio initialization failed; restart required");
    }

    control_enterIdle();
}

static void control_raiseError(enum feedback_code code, const char *cause)
{
    const bool isNewlyLatched = control_latchError(&control_errorLatch, code);

    if(isNewlyLatched)
    {
        LOG_ERR("%s: error %d latched", cause, code);

        const bool isIndicationDeferred = control_isIndicationDeferred();

        if(isIndicationDeferred)
        {
            LOG_INF("Unless it is an audio error, it is shown after the startup or after audio has stopped");
        }

        control_logLatchedErrors();
        control_applyErrorEffects();
    }
}

static void control_applyErrorEffects(void)
{
    bool isAudioStarted = ((control_currentState == CONTROL_STATE_STARTING) || (control_currentState == CONTROL_STATE_LISTENING) || (control_currentState == CONTROL_STATE_STOPPING));
    const bool isHaltedAtOnce = control_hasAdmission(&control_errorLatch, CONTROL_ADMISSION_HALTED_AT_ONCE);
    const bool isHalted = control_isHalted(&control_errorLatch);
    const bool isIndicationDeferred = control_isIndicationDeferred();

    if(isHalted && (control_currentState == CONTROL_STATE_ANALYSING))
    {
        LOG_INF("Analysis discarded for the latched error");
        control_hasSessionOutcome = false;
        control_returnToIdle();
    }
    else if(isHaltedAtOnce && (control_currentState != CONTROL_STATE_HALTED))
    {
        if(isAudioStarted)
        {
            /* L2_AUDIO stops itself on its own faults; this also mutes it for an audio error that another component detected. */
            (void)audio_postCommand(AUDIO_COMMAND_STOP, control_sessionIdentity);
        }

        LOG_ERR("Halted: every input is blocked until restart");
        control_currentState = CONTROL_STATE_HALTED;
    }
    else if(control_currentState == CONTROL_STATE_SENDING)
    {
        /* The error is shown at once and takes effect when the delivery job has ended. */
    }
    else if(!isIndicationDeferred)
    {
        control_enterIdle();
    }
    else
    {
        /* The error takes effect when audio has stopped. */
    }

    control_updateIndication();
}

static void control_logLatchedErrors(void)
{
    for(uint32_t index = 0U; index < control_errorLatch.errorCount; index++)
    {
        LOG_INF("Latched error %u of %u: %d", index + 1U, control_errorLatch.errorCount, control_errorLatch.errors[index]);
    }

    LOG_INF("Error to show: %d", control_getShownError(&control_errorLatch));
}

static void control_applyWiFiFeedback(enum feedback_code code)
{
    const bool isError = control_isError(code);

    if(isError)
    {
        if(code == FEEDBACK_WIFI_CLEANUP_FAILURE)
        {
            LOG_ERR("WIFI_CLEANUP_FAILURE reported; Wi-Fi disabled until restart");
        }

        control_wifiIndication = FEEDBACK_NONE;
        control_quickFlashFeedback = FEEDBACK_NONE;
        control_raiseError(code, "Communication error");
    }
    else if(code == FEEDBACK_WIFI_CONNECTED)
    {
        control_wifiIndication = FEEDBACK_NONE;
        control_startQuickFlashes(FEEDBACK_WIFI_CONNECTED);
    }
    else
    {
        control_wifiIndication = (((code == FEEDBACK_WIFI_CONNECTING) || (code == FEEDBACK_PORTAL_OPEN)) ? code : FEEDBACK_NONE);
        control_quickFlashFeedback = FEEDBACK_NONE;
        control_updateIndication();
    }
}

static void control_checkInputs(void)
{
    k_spinlock_key_t key = k_spin_lock(&control_inputLock);
    struct physicalinterface_listening_filter_reading switchReading = control_switchReading;
    bool isVolumeFailed = control_isVolumeFailed;
    k_spin_unlock(&control_inputLock, key);

    bool isListening = ((control_currentState == CONTROL_STATE_STARTING) || (control_currentState == CONTROL_STATE_LISTENING));
    bool isSwitchFailureLong = ((switchReading.status != PHYSICALINTERFACE_INPUT_VALID) && ((k_uptime_get() - switchReading.timestampMilliseconds) >= CONTROL_SWITCH_FAILURE_MILLISECONDS));

    if(isVolumeFailed)
    {
        control_raiseError(FEEDBACK_CONTROL_INPUT_FAILURE, "Volume potentiometer failed");
    }

    if(isListening && isSwitchFailureLong)
    {
        control_raiseError(FEEDBACK_CONTROL_INPUT_FAILURE, "Listening filter switch without a valid position for 1 s while listening");
    }
}

static void control_startQuickFlashes(enum feedback_code status)
{
    control_quickFlashFeedback = status;
    control_quickFlashesEnd = sys_timepoint_calc(K_MSEC(CONTROL_QUICK_FLASHES_MILLISECONDS));
    control_updateIndication();
}

static void control_checkQuickFlashes(void)
{
    bool isQuickFlashTimeOver = false;

    if(control_quickFlashFeedback != FEEDBACK_NONE)
    {
        isQuickFlashTimeOver = sys_timepoint_expired(control_quickFlashesEnd);
    }

    if(isQuickFlashTimeOver)
    {
        control_quickFlashFeedback = FEEDBACK_NONE;
        control_updateIndication();
    }
}

static struct physicalinterface_listening_filter_reading control_getSwitchReading(void)
{
    k_spinlock_key_t key = k_spin_lock(&control_inputLock);
    struct physicalinterface_listening_filter_reading reading = control_switchReading;
    k_spin_unlock(&control_inputLock, key);

    return reading;
}

static bool control_isIndicationDeferred(void)
{
    return ((control_currentState == CONTROL_STATE_STARTUP) || (control_currentState == CONTROL_STATE_STARTING) || (control_currentState == CONTROL_STATE_LISTENING) || (control_currentState == CONTROL_STATE_STOPPING) || (control_currentState == CONTROL_STATE_ANALYSING));
}

static enum feedback_code control_getStatusFeedback(void)
{
    enum feedback_code status = FEEDBACK_IDLE;

    switch(control_currentState)
    {
    case CONTROL_STATE_STARTUP:
        status = FEEDBACK_STARTUP_RUNNING;
        break;

    case CONTROL_STATE_LISTENING:
        status = (control_isMinimumLengthReached ? FEEDBACK_MEASUREMENT_MINIMUM_REACHED : FEEDBACK_MEASUREMENT_RUNNING);
        break;

    case CONTROL_STATE_STOPPING:
    case CONTROL_STATE_ANALYSING:
        status = FEEDBACK_ANALYSIS_RUNNING;
        break;

    case CONTROL_STATE_SENDING:
        status = FEEDBACK_DELIVERY_SENDING;
        break;

    case CONTROL_STATE_IDLE:
    case CONTROL_STATE_STARTING:
    case CONTROL_STATE_HALTED:
    default:
        if(control_quickFlashFeedback != FEEDBACK_NONE)
        {
            status = control_quickFlashFeedback;
        }
        else if(control_wifiIndication != FEEDBACK_NONE)
        {
            status = control_wifiIndication;
        }
        else
        {
            status = FEEDBACK_IDLE;
        }

        break;
    }

    return status;
}

static void control_takeBpmReports(void)
{
    uint32_t minimumLengthSessionIdentity = 0U;
    struct audio_session_outcome outcome;
    const bool hasMinimumLengthReport = audio_takeMinimumLengthReport(&minimumLengthSessionIdentity);
    const bool hasOutcome = audio_takeSessionOutcome(&outcome);
    const bool isSessionRunning = ((control_currentState == CONTROL_STATE_LISTENING) || (control_currentState == CONTROL_STATE_STOPPING));
    const bool isOutcomeAwaited = (isSessionRunning || (control_currentState == CONTROL_STATE_ANALYSING));

    if(hasMinimumLengthReport && (minimumLengthSessionIdentity == control_sessionIdentity) && isSessionRunning)
    {
        LOG_INF("Session reached the minimum length");
        control_isMinimumLengthReached = true;
        control_updateIndication();
    }

    if(hasOutcome && (outcome.sessionIdentity == control_sessionIdentity) && isOutcomeAwaited)
    {
        control_sessionOutcome = outcome;
        control_hasSessionOutcome = true;

        if(control_currentState == CONTROL_STATE_ANALYSING)
        {
            control_finishSession();
        }
    }
}

static void control_enterAnalysing(void)
{
    const bool isHalted = control_isHalted(&control_errorLatch);

    if(isHalted)
    {
        LOG_INF("Listening stopped; session discarded for the latched error");
        control_returnToIdle();
    }
    else
    {
        LOG_INF("Listening stopped; analysing");
        control_currentState = CONTROL_STATE_ANALYSING;
        control_updateIndication();

        if(control_hasSessionOutcome)
        {
            control_finishSession();
        }
    }
}

static void control_finishSession(void)
{
    const struct audio_session_outcome outcome = control_sessionOutcome;
    const int beatsPerMinuteTenths = (int)((outcome.beatsPerMinute * 10.0f) + 0.5f);
    struct communication_delivery delivery;
    int submissionResult = -ENOENT;

    control_hasSessionOutcome = false;

    const bool hasDelivery = control_buildDelivery(&outcome, control_sessionEndMonotonicMicroseconds, &delivery);

    if(hasDelivery)
    {
        submissionResult = communication_submitDelivery(&delivery, control_deliveryDeadline);
    }

    /* After the submission, so an admitted job already holds the lease when L2_COMMUNICATION returns to Idle. */
    (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);

    const enum feedback_code submissionError = control_getSubmissionError(submissionResult);

    control_isDeliveryAwaited = (hasDelivery && (submissionResult == 0));

    if(control_isDeliveryAwaited)
    {
        LOG_INF("%s handed to COMMUNICATION", ((delivery.kind == COMMUNICATION_DELIVERY_HEART_RATE) ? "Heart rate" : "Error report"));
        control_currentState = CONTROL_STATE_SENDING;
        control_updateIndication();
    }
    else
    {
        control_enterIdle();
    }

    if(hasDelivery && (submissionResult == -ENOENT))
    {
        LOG_INF("Wi-Fi not configured: result not sent");
    }
    else if(submissionError != FEEDBACK_NONE)
    {
        LOG_WRN("Delivery not admitted (%d): result lost", submissionResult);
    }
    else
    {
        /* Admitted, or nothing to deliver. */
    }

    switch(outcome.kind)
    {
    case AUDIO_SESSION_OUTCOME_VALID:
        LOG_INF("Heart rate %d.%d BPM over %u samples, %u covered",
                (beatsPerMinuteTenths / 10),
                (beatsPerMinuteTenths % 10),
                outcome.sessionLengthSamples,
                (uint32_t)outcome.coveredSamples);
        break;

    case AUDIO_SESSION_OUTCOME_INVALID:
        LOG_INF("Heart rate invalid, reason %d", outcome.reason);
        control_raiseError(FEEDBACK_MEASUREMENT_INVALID, "Session result invalid");
        break;

    case AUDIO_SESSION_OUTCOME_CANCELLED:
    default:
        LOG_INF("Session cancelled: shorter than the minimum length");
        break;
    }

    if(submissionError != FEEDBACK_NONE)
    {
        control_raiseError(submissionError, "Result cannot be sent");
    }
}

static void control_checkDelivery(void)
{
    enum feedback_code feedback = FEEDBACK_NONE;

    if(control_isDeliveryAwaited)
    {
        feedback = control_getDeliveryOutcomeFeedback(communication_getDeliveryOutcome());
    }

    if(feedback != FEEDBACK_NONE)
    {
        const bool isSending = (control_currentState == CONTROL_STATE_SENDING);

        control_isDeliveryAwaited = false;

        if(isSending)
        {
            control_enterIdle();
        }

        if(feedback == FEEDBACK_DELIVERY_RECEIVED)
        {
            LOG_INF("Result received by the server");

            if(isSending)
            {
                control_startQuickFlashes(FEEDBACK_DELIVERY_RECEIVED);
            }
        }
        else
        {
            control_raiseError(feedback, "Delivery ended without receipt; result lost");
        }
    }
}

static enum audio_listening_path control_getListeningPath(enum physicalinterface_listening_filter filter)
{
    enum audio_listening_path path = AUDIO_LISTENING_PATH_RAW;

    if(filter == PHYSICALINTERFACE_LISTENING_FILTER_MURMUR)
    {
        path = AUDIO_LISTENING_PATH_MURMUR;
    }
    else if(filter == PHYSICALINTERFACE_LISTENING_FILTER_BPM)
    {
        path = AUDIO_LISTENING_PATH_BPM;
    }
    else
    {
        path = AUDIO_LISTENING_PATH_RAW;
    }

    return path;
}

static void control_updateIndication(void)
{
    enum feedback_code feedback = control_selectFeedback(&control_errorLatch, control_isIndicationDeferred(), control_getStatusFeedback());

    if(feedback != control_shownFeedback)
    {
        physicalinterface_showFeedback(feedback);
        control_shownFeedback = feedback;
    }
}

/** @} */
