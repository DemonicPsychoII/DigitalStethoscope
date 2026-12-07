/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L2_CONTROL
 * @{
 * @file
 * Implementation of the L2_CONTROL module (P10, P11, P13, P22, P23).
 */

#include "control.h"

#include <errno.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/clock.h>

#include "audio.h"
#include "communication.h"
#include "feedback.h"
#include "physicalinterface.h"

#define CONTROL_LAMP_TEST_MINIMUM_MILLISECONDS     1000  /**< P22: startup lamp test minimum. */
#define CONTROL_QUICK_FLASHES_MILLISECONDS         1500  /**< P22: three quick flashes at 2 Hz. */
#define CONTROL_ACKNOWLEDGEMENT_FLASH_MILLISECONDS 1000  /**< P22: 1 s acknowledgement flash. */
#define CONTROL_WIFI_STOP_WAIT_MILLISECONDS        5000  /**< P23: Wi-Fi cleanup cap. */
#define CONTROL_DELIVERY_DEADLINE_MILLISECONDS     10000 /**< P13: delivery deadline from Stop. */
#define CONTROL_INPUT_CHECK_MILLISECONDS           100   /**< Within P10 500 ms status budget. */
#define CONTROL_SWITCH_FAILURE_MILLISECONDS        1000  /**< Invalid switch duration while listening. */
#define CONTROL_STARTUP_RETRY_MILLISECONDS         10
#define CONTROL_THREAD_STACK_SIZE                  2048
#define CONTROL_THREAD_PRIORITY                    5
#define CONTROL_EVENT_QUEUE_LENGTH                 16 /**< P11: 16 control events. */
#define CONTROL_AUDIO_EVENT_RESERVE                2U /**< Slots kept free for L2_AUDIO reports. */
#define CONTROL_HEART_RATE_DECIMAL_PLACES          1U /**< P07: 0.1 BPM resolution. */
#define CONTROL_HEART_RATE_SCALE                   10.0f

enum control_state
{
    CONTROL_STATE_STARTUP,
    CONTROL_STATE_IDLE,
    CONTROL_STATE_STARTING,
    CONTROL_STATE_LISTENING,
    CONTROL_STATE_STOPPING,
    CONTROL_STATE_ANALYSING,
    CONTROL_STATE_SENDING,
    CONTROL_STATE_HALTED,
};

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

struct control_event
{
    enum control_event_type type;
    enum feedback_code code;
    struct audio_validity_update validityUpdate;
};

enum control_priority
{
    CONTROL_PRIORITY_INFORMATION,
    CONTROL_PRIORITY_LOW,
    CONTROL_PRIORITY_MEDIUM,
};

enum control_clear_rule
{
    CONTROL_CLEAR_RULE_NONE,
    CONTROL_CLEAR_RULE_SHORT_PRESS,
    CONTROL_CLEAR_RULE_RESTART,
};

enum control_admission
{
    CONTROL_ADMISSION_NONE,
    CONTROL_ADMISSION_START_PERMITTED,
    CONTROL_ADMISSION_START_BLOCKED,
    CONTROL_ADMISSION_HALTED,
    CONTROL_ADMISSION_HALTED_AT_ONCE,
};

struct control_error_row
{
    enum control_priority priority;
    enum control_clear_rule clearRule;
    enum control_admission admission;
};

struct control_error_latch
{
    enum feedback_code errors[FEEDBACK_CODE_COUNT];
    uint32_t errorCount;
};

enum control_press_action
{
    CONTROL_PRESS_IGNORE,
    CONTROL_PRESS_ACKNOWLEDGE,
    CONTROL_PRESS_REJECT,
    CONTROL_PRESS_WORKFLOW,
};

/* clang-format off */
static const struct control_error_row control_ErrorRows[FEEDBACK_CODE_COUNT] = {
    [FEEDBACK_DELIVERY_FAILURE]            = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_BLOCKED},
    [FEEDBACK_DELIVERY_NOT_POSSIBLE]       = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_BLOCKED},
    [FEEDBACK_SERVER_CONNECTION_FAILURE]   = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_DEVICE_REGISTRATION_FAILURE] = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_MICROPHONE_FAILURE]          = {CONTROL_PRIORITY_MEDIUM, CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED_AT_ONCE},
    [FEEDBACK_AUDIO_WORKER_STALL]          = {CONTROL_PRIORITY_MEDIUM, CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED_AT_ONCE},
    [FEEDBACK_AUDIO_OUTPUT_FAILURE]        = {CONTROL_PRIORITY_MEDIUM, CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED_AT_ONCE},
    [FEEDBACK_HEART_RATE_WORKER_STALL]     = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED},
    [FEEDBACK_MEASUREMENT_INVALID]         = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_BLOCKED},
    [FEEDBACK_CONTROL_INPUT_FAILURE]       = {CONTROL_PRIORITY_MEDIUM, CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED},
    [FEEDBACK_JOIN_FAILURE]                = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_RECONNECT_FAILURE]           = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_SCAN_FAILURE]                = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_HOTSPOT_START_FAILURE]       = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_WIFI_SETTINGS_SAVE_FAILURE]  = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_WIFI_CLEANUP_FAILURE]        = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_START_PERMITTED},
    [FEEDBACK_SETTINGS_READ_FAILURE]       = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED},
    [FEEDBACK_SETTINGS_SAVE_FAILURE]       = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED},
    [FEEDBACK_STARTUP_FAILURE]             = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED},
    [FEEDBACK_RESET_UNEXPECTED]            = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_SHORT_PRESS, CONTROL_ADMISSION_START_BLOCKED},
    [FEEDBACK_SESSION_CONTEXT_CHANGE]      = {CONTROL_PRIORITY_LOW,    CONTROL_CLEAR_RULE_RESTART,     CONTROL_ADMISSION_HALTED},
};
/* clang-format on */

static const enum audio_listening_path control_ListeningPaths[] = {
    [PHYSICALINTERFACE_LISTENING_FILTER_RAW] = AUDIO_LISTENING_PATH_RAW,
    [PHYSICALINTERFACE_LISTENING_FILTER_MURMUR] = AUDIO_LISTENING_PATH_MURMUR,
    [PHYSICALINTERFACE_LISTENING_FILTER_BPM] = AUDIO_LISTENING_PATH_BPM,
};

static k_timepoint_t control_LampTestEnd;
static enum feedback_code control_InitialAudioFault = FEEDBACK_NONE;

static enum control_state control_CurrentState;
static struct control_error_latch control_ErrorLatch;
static enum feedback_code control_WiFiIndication = FEEDBACK_NONE;
static enum feedback_code control_QuickFlashFeedback = FEEDBACK_NONE;
static k_timepoint_t control_QuickFlashesEnd;
static k_timepoint_t control_AcknowledgementFlashEnd;
static enum feedback_code control_ShownFeedback = FEEDBACK_NONE;

static struct k_spinlock control_InputLock;
static struct physicalinterface_listening_filter_reading control_SwitchReading = {
    .filter = PHYSICALINTERFACE_SAFE_LISTENING_FILTER,
    .status = PHYSICALINTERFACE_INPUT_FAILED,
    .timestampMilliseconds = 0,
};
static bool control_IsVolumeFailed;

static uint32_t control_SessionIdentity;
static bool control_IsMinimumLengthReached;
static bool control_HasSessionOutcome;
static struct audio_session_outcome control_SessionOutcome;
static uint64_t control_SessionEndMonotonicMicroseconds;
static k_timepoint_t control_DeliveryDeadline;
static bool control_IsDeliveryAwaited;

static struct k_poll_signal control_ReportSignal = K_POLL_SIGNAL_INITIALIZER(control_ReportSignal);

K_MUTEX_DEFINE(control_InputEventLock);
K_THREAD_STACK_DEFINE(control_Stack, CONTROL_THREAD_STACK_SIZE);
K_MSGQ_DEFINE(control_Events, sizeof(struct control_event), CONTROL_EVENT_QUEUE_LENGTH, 4);

static struct k_thread control_ThreadData;

LOG_MODULE_REGISTER(control, LOG_LEVEL_INF);

static bool control_isError(enum feedback_code code)
{
    return ((int)code >= (int)FEEDBACK_NONE) && ((int)code < (int)FEEDBACK_CODE_COUNT) && (control_ErrorRows[code].priority != CONTROL_PRIORITY_INFORMATION);
}

static bool control_latchError(struct control_error_latch *latch, enum feedback_code code)
{
    if(!control_isError(code) || (latch->errorCount >= (uint32_t)FEEDBACK_CODE_COUNT))
    {
        return false;
    }

    for(uint32_t index = 0U; index < latch->errorCount; index++)
    {
        if(latch->errors[index] == code)
        {
            return false;
        }
    }

    latch->errors[latch->errorCount++] = code;
    return true;
}

static uint32_t control_getShownErrorIndex(const struct control_error_latch *latch)
{
    uint32_t shownIndex = 0U;

    for(uint32_t index = 1U; index < latch->errorCount; index++)
    {
        if(control_ErrorRows[latch->errors[index]].priority > control_ErrorRows[latch->errors[shownIndex]].priority)
        {
            shownIndex = index;
        }
    }

    return shownIndex;
}

static enum feedback_code control_getShownError(const struct control_error_latch *latch)
{
    return (latch->errorCount > 0U) ? latch->errors[control_getShownErrorIndex(latch)] : FEEDBACK_NONE;
}

static bool control_acknowledgeShownError(struct control_error_latch *latch)
{
    if(latch->errorCount == 0U)
    {
        return false;
    }

    const uint32_t shownIndex = control_getShownErrorIndex(latch);

    if(control_ErrorRows[latch->errors[shownIndex]].clearRule != CONTROL_CLEAR_RULE_SHORT_PRESS)
    {
        return false;
    }

    for(uint32_t index = shownIndex; (index + 1U) < latch->errorCount; index++)
    {
        latch->errors[index] = latch->errors[index + 1U];
    }

    latch->errorCount--;
    return true;
}

static bool control_hasAdmission(const struct control_error_latch *latch, enum control_admission admission)
{
    for(uint32_t index = 0U; index < latch->errorCount; index++)
    {
        if(control_ErrorRows[latch->errors[index]].admission == admission)
        {
            return true;
        }
    }

    return false;
}

static bool control_isHalted(const struct control_error_latch *latch)
{
    return control_hasAdmission(latch, CONTROL_ADMISSION_HALTED) || control_hasAdmission(latch, CONTROL_ADMISSION_HALTED_AT_ONCE);
}

static bool control_isHaltedNow(const struct control_error_latch *latch, bool isIndicationDeferred)
{
    return control_hasAdmission(latch, CONTROL_ADMISSION_HALTED_AT_ONCE) || (!isIndicationDeferred && control_isHalted(latch));
}

static enum feedback_code control_selectFeedback(const struct control_error_latch *latch, bool isIndicationDeferred, enum feedback_code status)
{
    const enum feedback_code shownError = control_getShownError(latch);

    if(control_hasAdmission(latch, CONTROL_ADMISSION_HALTED_AT_ONCE) || (!isIndicationDeferred && (shownError != FEEDBACK_NONE)))
    {
        return shownError;
    }

    return status;
}

static enum control_press_action control_decideShortPress(const struct control_error_latch *latch, bool isIndicationDeferred)
{
    if(control_isHaltedNow(latch, isIndicationDeferred))
    {
        return CONTROL_PRESS_IGNORE;
    }

    if(isIndicationDeferred)
    {
        return CONTROL_PRESS_WORKFLOW;
    }

    const enum feedback_code shownError = control_getShownError(latch);

    if((shownError != FEEDBACK_NONE) && (control_ErrorRows[shownError].clearRule == CONTROL_CLEAR_RULE_SHORT_PRESS))
    {
        return CONTROL_PRESS_ACKNOWLEDGE;
    }

    if(control_hasAdmission(latch, CONTROL_ADMISSION_START_BLOCKED))
    {
        return CONTROL_PRESS_REJECT;
    }

    return CONTROL_PRESS_WORKFLOW;
}

static bool control_buildDelivery(const struct audio_session_outcome *outcome, uint64_t measurementEndMonotonicMicroseconds, struct communication_delivery *delivery)
{
    switch(outcome->kind)
    {
    case AUDIO_SESSION_OUTCOME_VALID:
        delivery->measurementEndMonotonicMicroseconds = measurementEndMonotonicMicroseconds;
        delivery->kind = COMMUNICATION_DELIVERY_HEART_RATE;
        delivery->heartRateScaled = (uint32_t)((outcome->beatsPerMinute * CONTROL_HEART_RATE_SCALE) + 0.5f);
        delivery->heartRateDecimalPlaces = CONTROL_HEART_RATE_DECIMAL_PLACES;
        return true;

    case AUDIO_SESSION_OUTCOME_INVALID:
        delivery->measurementEndMonotonicMicroseconds = measurementEndMonotonicMicroseconds;
        delivery->kind = COMMUNICATION_DELIVERY_POOR_SIGNAL;
        delivery->heartRateScaled = 0U;
        delivery->heartRateDecimalPlaces = 0U;
        return true;

    default:
        return false;
    }
}

static enum feedback_code control_getDeliveryOutcomeFeedback(enum communication_delivery_outcome outcome)
{
    switch(outcome)
    {
    case COMMUNICATION_DELIVERY_DELIVERED:
        return FEEDBACK_DELIVERY_RECEIVED;

    case COMMUNICATION_DELIVERY_FAILED:
        return FEEDBACK_DELIVERY_FAILURE;

    case COMMUNICATION_DELIVERY_NO_CLOCK:
        return FEEDBACK_SERVER_CONNECTION_FAILURE;

    default:
        return FEEDBACK_NONE;
    }
}

static bool control_postInputEvent(const struct control_event *event, k_timeout_t lockTimeout)
{
    if(k_mutex_lock(&control_InputEventLock, lockTimeout) != 0)
    {
        return false;
    }

    bool isPosted = false;

    if(k_msgq_num_free_get(&control_Events) > CONTROL_AUDIO_EVENT_RESERVE)
    {
        isPosted = (k_msgq_put(&control_Events, event, K_NO_WAIT) == 0);
    }

    (void)k_mutex_unlock(&control_InputEventLock);
    return isPosted;
}

static void control_handleButton(enum physicalinterface_button_event event, int64_t timestampMilliseconds)
{
    ARG_UNUSED(timestampMilliseconds);

    const struct control_event controlEvent = {
        .type = (event == PHYSICALINTERFACE_BUTTON_LONG_PRESS) ? CONTROL_EVENT_BUTTON_LONG_PRESS : CONTROL_EVENT_BUTTON_SHORT_PRESS,
        .code = FEEDBACK_NONE,
    };

    if(!control_postInputEvent(&controlEvent, K_FOREVER))
    {
        LOG_WRN("Button event rejected: control queue full");
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
    }
}

static void control_handleListeningFilter(const struct physicalinterface_listening_filter_reading *reading)
{
    k_spinlock_key_t key = k_spin_lock(&control_InputLock);
    control_SwitchReading = *reading;
    k_spin_unlock(&control_InputLock, key);

    if(reading->status == PHYSICALINTERFACE_INPUT_VALID)
    {
        audio_setListeningPath(control_ListeningPaths[reading->filter]);
    }
    else
    {
        LOG_WRN("Listening filter switch has no valid position");
    }
}

static void control_handleVolume(const struct physicalinterface_volume_reading *reading)
{
    const uint8_t volumePercent = (reading->status == PHYSICALINTERFACE_INPUT_VALID) ? reading->percent : PHYSICALINTERFACE_SAFE_VOLUME_PERCENT;

    audio_setVolume(volumePercent);

    k_spinlock_key_t key = k_spin_lock(&control_InputLock);
    control_IsVolumeFailed = control_IsVolumeFailed || (reading->status == PHYSICALINTERFACE_INPUT_FAILED);
    k_spin_unlock(&control_InputLock, key);

    if(reading->status == PHYSICALINTERFACE_INPUT_FAILED)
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

    if(k_msgq_put(&control_Events, &controlEvent, K_NO_WAIT) != 0)
    {
        LOG_ERR("Control event %d lost: queue full", controlEvent.type);
    }
}

static void control_handleWiFiFeedback(enum feedback_code code)
{
    const struct control_event controlEvent = {
        .type = CONTROL_EVENT_WIFI_FEEDBACK,
        .code = code,
    };

    if(!control_postInputEvent(&controlEvent, K_FOREVER))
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

    if(!control_postInputEvent(&controlEvent, K_NO_WAIT))
    {
        LOG_DBG("Validity update dropped: control queue full or busy");
    }
}

static void control_raiseReportSignal(void)
{
    (void)k_poll_signal_raise(&control_ReportSignal, 0);
}

static bool control_isIndicationDeferred(void)
{
    return (control_CurrentState == CONTROL_STATE_STARTUP) ||
           (control_CurrentState == CONTROL_STATE_STARTING) ||
           (control_CurrentState == CONTROL_STATE_LISTENING) ||
           (control_CurrentState == CONTROL_STATE_STOPPING) ||
           (control_CurrentState == CONTROL_STATE_ANALYSING);
}

static enum feedback_code control_getStatusFeedback(void)
{
    switch(control_CurrentState)
    {
    case CONTROL_STATE_STARTUP:
        return FEEDBACK_STARTUP_RUNNING;

    case CONTROL_STATE_LISTENING:
        return control_IsMinimumLengthReached ? FEEDBACK_MEASUREMENT_MINIMUM_REACHED : FEEDBACK_MEASUREMENT_RUNNING;

    case CONTROL_STATE_STOPPING:
    case CONTROL_STATE_ANALYSING:
        return FEEDBACK_ANALYSIS_RUNNING;

    case CONTROL_STATE_SENDING:
        return FEEDBACK_DELIVERY_SENDING;

    default:
        if(control_QuickFlashFeedback != FEEDBACK_NONE)
        {
            return control_QuickFlashFeedback;
        }

        return (control_WiFiIndication != FEEDBACK_NONE) ? control_WiFiIndication : FEEDBACK_IDLE;
    }
}

static void control_updateIndication(void)
{
    const enum feedback_code feedback = control_selectFeedback(&control_ErrorLatch, control_isIndicationDeferred(), control_getStatusFeedback());

    if(feedback != control_ShownFeedback)
    {
        physicalinterface_showFeedback(feedback);
        control_ShownFeedback = feedback;
    }
}

static void control_enterIdle(void)
{
    if(control_isHalted(&control_ErrorLatch))
    {
        if(control_CurrentState != CONTROL_STATE_HALTED)
        {
            LOG_ERR("Halted: every input is blocked until restart");
        }

        control_CurrentState = CONTROL_STATE_HALTED;
    }
    else
    {
        control_CurrentState = CONTROL_STATE_IDLE;
    }

    control_updateIndication();
}

static void control_startQuickFlashes(enum feedback_code status)
{
    control_QuickFlashFeedback = status;
    control_QuickFlashesEnd = sys_timepoint_calc(K_MSEC(CONTROL_QUICK_FLASHES_MILLISECONDS));
    control_updateIndication();
}

static void control_logLatchedErrors(void)
{
    for(uint32_t index = 0U; index < control_ErrorLatch.errorCount; index++)
    {
        LOG_DBG("Latched error %u of %u: %d", index + 1U, control_ErrorLatch.errorCount, control_ErrorLatch.errors[index]);
    }

    LOG_DBG("Error to show: %d", control_getShownError(&control_ErrorLatch));
}

static void control_applyErrorEffects(void)
{
    const bool isAudioStarted = (control_CurrentState == CONTROL_STATE_STARTING) ||
                                (control_CurrentState == CONTROL_STATE_LISTENING) ||
                                (control_CurrentState == CONTROL_STATE_STOPPING);

    if(control_isHalted(&control_ErrorLatch) && (control_CurrentState == CONTROL_STATE_ANALYSING))
    {
        control_HasSessionOutcome = false;
        (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);
        control_enterIdle();
    }
    else if(control_hasAdmission(&control_ErrorLatch, CONTROL_ADMISSION_HALTED_AT_ONCE) && (control_CurrentState != CONTROL_STATE_HALTED))
    {
        if(isAudioStarted)
        {
            /* L2_AUDIO stops itself on its own faults; this also mutes it for an audio error detected elsewhere. */
            (void)audio_postCommand(AUDIO_COMMAND_STOP, control_SessionIdentity);
        }

        LOG_ERR("Halted: every input is blocked until restart");
        control_CurrentState = CONTROL_STATE_HALTED;
    }
    else if((control_CurrentState != CONTROL_STATE_SENDING) && !control_isIndicationDeferred())
    {
        control_enterIdle();
    }

    control_updateIndication();
}

static void control_raiseError(enum feedback_code code, const char *cause)
{
    if(!control_latchError(&control_ErrorLatch, code))
    {
        return;
    }

    LOG_ERR("%s: error %d latched", cause, code);
    control_logLatchedErrors();
    control_applyErrorEffects();
}

static void control_applyWiFiFeedback(enum feedback_code code)
{
    if(control_isError(code))
    {
        if(code == FEEDBACK_WIFI_CLEANUP_FAILURE)
        {
            LOG_ERR("WIFI_CLEANUP_FAILURE reported; Wi-Fi disabled until restart");
        }

        control_WiFiIndication = FEEDBACK_NONE;
        control_QuickFlashFeedback = FEEDBACK_NONE;
        control_raiseError(code, "Communication error");
        return;
    }

    if(code == FEEDBACK_WIFI_CONNECTED)
    {
        control_WiFiIndication = FEEDBACK_NONE;
        control_startQuickFlashes(FEEDBACK_WIFI_CONNECTED);
        return;
    }

    control_WiFiIndication = ((code == FEEDBACK_WIFI_CONNECTING) || (code == FEEDBACK_PORTAL_OPEN)) ? code : FEEDBACK_NONE;
    control_QuickFlashFeedback = FEEDBACK_NONE;
    control_updateIndication();
}

static void control_checkInputs(void)
{
    k_spinlock_key_t key = k_spin_lock(&control_InputLock);
    const struct physicalinterface_listening_filter_reading switchReading = control_SwitchReading;
    const bool isVolumeFailed = control_IsVolumeFailed;
    k_spin_unlock(&control_InputLock, key);

    if(isVolumeFailed)
    {
        control_raiseError(FEEDBACK_CONTROL_INPUT_FAILURE, "Volume potentiometer failed");
    }

    if(((control_CurrentState == CONTROL_STATE_STARTING) || (control_CurrentState == CONTROL_STATE_LISTENING)) &&
       (switchReading.status != PHYSICALINTERFACE_INPUT_VALID) &&
       ((k_uptime_get() - switchReading.timestampMilliseconds) >= CONTROL_SWITCH_FAILURE_MILLISECONDS))
    {
        control_raiseError(FEEDBACK_CONTROL_INPUT_FAILURE, "Listening filter switch without a valid position for 1 s while listening");
    }
}

static void control_finishSession(void)
{
    const struct audio_session_outcome outcome = control_SessionOutcome;
    const int beatsPerMinuteTenths = (int)((outcome.beatsPerMinute * 10.0f) + 0.5f);
    struct communication_delivery delivery;
    int submissionResult = -ENOENT;

    control_HasSessionOutcome = false;

    const bool hasDelivery = control_buildDelivery(&outcome, control_SessionEndMonotonicMicroseconds, &delivery);

    if(hasDelivery)
    {
        submissionResult = communication_submitDelivery(&delivery, control_DeliveryDeadline);
    }

    /* After the submission, so an admitted job already holds the lease when L2_COMMUNICATION returns to Idle. */
    (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);

    const enum feedback_code submissionError = ((submissionResult == 0) || (submissionResult == -ENOENT)) ? FEEDBACK_NONE : FEEDBACK_DELIVERY_NOT_POSSIBLE;

    control_IsDeliveryAwaited = hasDelivery && (submissionResult == 0);

    if(control_IsDeliveryAwaited)
    {
        control_CurrentState = CONTROL_STATE_SENDING;
        control_updateIndication();
    }
    else
    {
        control_enterIdle();
    }

    if(submissionError != FEEDBACK_NONE)
    {
        LOG_WRN("Delivery not admitted (%d): result lost", submissionResult);
    }

    switch(outcome.kind)
    {
    case AUDIO_SESSION_OUTCOME_VALID:
        LOG_INF("Heart rate %d.%d BPM over %u samples, %u covered",
                beatsPerMinuteTenths / 10,
                beatsPerMinuteTenths % 10,
                outcome.sessionLengthSamples,
                (uint32_t)outcome.coveredSamples);
        break;

    case AUDIO_SESSION_OUTCOME_INVALID:
        LOG_INF("Heart rate invalid, reason %d", outcome.reason);
        control_raiseError(FEEDBACK_MEASUREMENT_INVALID, "Session result invalid");
        break;

    default:
        LOG_INF("Session cancelled: shorter than the minimum length");
        break;
    }

    if(submissionError != FEEDBACK_NONE)
    {
        control_raiseError(submissionError, "Result cannot be sent");
    }
}

static void control_enterAnalysing(void)
{
    if(control_isHalted(&control_ErrorLatch))
    {
        (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);
        control_enterIdle();
        return;
    }

    LOG_INF("Listening stopped; analysing");
    control_CurrentState = CONTROL_STATE_ANALYSING;
    control_updateIndication();

    if(control_HasSessionOutcome)
    {
        control_finishSession();
    }
}

static void control_takeBpmReports(void)
{
    uint32_t minimumLengthSessionIdentity = 0U;
    struct audio_session_outcome outcome;
    const bool isSessionRunning = (control_CurrentState == CONTROL_STATE_LISTENING) || (control_CurrentState == CONTROL_STATE_STOPPING);

    if(audio_takeMinimumLengthReport(&minimumLengthSessionIdentity) && (minimumLengthSessionIdentity == control_SessionIdentity) && isSessionRunning)
    {
        control_IsMinimumLengthReached = true;
        control_updateIndication();
    }

    if(audio_takeSessionOutcome(&outcome) && (outcome.sessionIdentity == control_SessionIdentity) && (isSessionRunning || (control_CurrentState == CONTROL_STATE_ANALYSING)))
    {
        control_SessionOutcome = outcome;
        control_HasSessionOutcome = true;

        if(control_CurrentState == CONTROL_STATE_ANALYSING)
        {
            control_finishSession();
        }
    }
}

static void control_checkDelivery(void)
{
    if(!control_IsDeliveryAwaited)
    {
        return;
    }

    const enum feedback_code feedback = control_getDeliveryOutcomeFeedback(communication_getDeliveryOutcome());

    if(feedback == FEEDBACK_NONE)
    {
        return;
    }

    const bool isSending = (control_CurrentState == CONTROL_STATE_SENDING);

    control_IsDeliveryAwaited = false;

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

static void control_startListening(void)
{
    k_spinlock_key_t key = k_spin_lock(&control_InputLock);
    const struct physicalinterface_listening_filter_reading switchReading = control_SwitchReading;
    k_spin_unlock(&control_InputLock, key);

    if(switchReading.status != PHYSICALINTERFACE_INPUT_VALID)
    {
        control_raiseError(FEEDBACK_CONTROL_INPUT_FAILURE, "No valid listening filter switch position at Start");
        return;
    }

    control_SessionIdentity++;
    control_IsMinimumLengthReached = false;
    control_HasSessionOutcome = false;
    control_CurrentState = CONTROL_STATE_STARTING;
    control_QuickFlashFeedback = FEEDBACK_NONE;
    (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STARTED);

    if(communication_waitForWiFiStop(K_MSEC(CONTROL_WIFI_STOP_WAIT_MILLISECONDS)) != 0)
    {
        LOG_WRN("Wi-Fi work did not stop in time; audio stays stopped");
    }
    else if(audio_postCommand(AUDIO_COMMAND_START, control_SessionIdentity) == 0)
    {
        return;
    }
    else
    {
        LOG_ERR("AUDIO did not accept Start");
    }

    (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);
    control_enterIdle();
    physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
}

static void control_handleWorkflowShortPress(void)
{
    switch(control_CurrentState)
    {
    case CONTROL_STATE_IDLE:
        control_startListening();
        break;

    case CONTROL_STATE_LISTENING:
        if(audio_postCommand(AUDIO_COMMAND_STOP, control_SessionIdentity) == 0)
        {
            control_SessionEndMonotonicMicroseconds = k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
            control_DeliveryDeadline = sys_timepoint_calc(K_MSEC(CONTROL_DELIVERY_DEADLINE_MILLISECONDS));
            control_CurrentState = CONTROL_STATE_STOPPING;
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

        if(control_CurrentState == CONTROL_STATE_SENDING)
        {
            LOG_DBG("Start during sending: cancelling the delivery");
        }

        control_startListening();
        break;

    default:
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        break;
    }
}

static void control_handleShortPress(void)
{
    switch(control_decideShortPress(&control_ErrorLatch, control_isIndicationDeferred()))
    {
    case CONTROL_PRESS_ACKNOWLEDGE:
        if(sys_timepoint_expired(control_AcknowledgementFlashEnd))
        {
            const enum feedback_code shownError = control_getShownError(&control_ErrorLatch);

            (void)control_acknowledgeShownError(&control_ErrorLatch);
            LOG_INF("Error %d acknowledged", shownError);
            control_logLatchedErrors();

            physicalinterface_showFeedback(FEEDBACK_ERROR_ACKNOWLEDGED);
            control_ShownFeedback = FEEDBACK_ERROR_ACKNOWLEDGED;
            control_AcknowledgementFlashEnd = sys_timepoint_calc(K_MSEC(CONTROL_ACKNOWLEDGEMENT_FLASH_MILLISECONDS));
            control_updateIndication();
        }
        break;

    case CONTROL_PRESS_REJECT:
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        break;

    case CONTROL_PRESS_WORKFLOW:
        control_handleWorkflowShortPress();
        break;

    default:
        break;
    }
}

static void control_handleLongPress(void)
{
    if(control_isHaltedNow(&control_ErrorLatch, control_isIndicationDeferred()))
    {
        return;
    }

    if(control_CurrentState != CONTROL_STATE_IDLE)
    {
        physicalinterface_showFeedback(FEEDBACK_INPUT_REJECTED);
        return;
    }

    if(communication_postEvent(COMMUNICATION_EVENT_SETUP_REQUESTED) != 0)
    {
        LOG_WRN("Wi-Fi setup request was not accepted");
        return;
    }

    physicalinterface_showFeedback(FEEDBACK_BUTTON_HOLD_ACKNOWLEDGED);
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
        if(control_CurrentState == CONTROL_STATE_STARTING)
        {
            LOG_INF("Listening");
            control_CurrentState = CONTROL_STATE_LISTENING;
            control_updateIndication();
        }
        break;

    case CONTROL_EVENT_AUDIO_STOPPED:
        if(control_CurrentState == CONTROL_STATE_STOPPING)
        {
            control_enterAnalysing();
        }
        break;

    case CONTROL_EVENT_VALIDITY_UPDATE:
        if(event->validityUpdate.sessionIdentity == control_SessionIdentity)
        {
            LOG_DBG("Window %s: %d tenths of a BPM, reason %d",
                    event->validityUpdate.accepted ? "accepted" : "rejected",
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
        if(control_InitialAudioFault != FEEDBACK_NONE)
        {
            control_raiseError(control_InitialAudioFault, "Audio initialization failed; restart required");
        }

        control_enterIdle();
        break;

    default:
        break;
    }
}

static void control_handleWakeUp(void)
{
    struct control_event event;
    unsigned int isReportSignalled = 0U;
    int reportSignalResult = 0;

    if(k_msgq_get(&control_Events, &event, K_NO_WAIT) == 0)
    {
        control_dispatch(&event);
    }

    /* Check inputs before reports so a halting input error discards an outcome arriving in the same pass. */
    control_checkInputs();
    k_poll_signal_check(&control_ReportSignal, &isReportSignalled, &reportSignalResult);

    if(isReportSignalled != 0U)
    {
        /* Reset before reading slots so a concurrent report raises the signal again. */
        k_poll_signal_reset(&control_ReportSignal);
        control_takeBpmReports();
    }

    control_checkDelivery();

    if((control_QuickFlashFeedback != FEEDBACK_NONE) && sys_timepoint_expired(control_QuickFlashesEnd))
    {
        control_QuickFlashFeedback = FEEDBACK_NONE;
        control_updateIndication();
    }
}

static void control_thread(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);

    struct k_poll_event pollEvents[] = {
        K_POLL_EVENT_STATIC_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &control_Events, 0),
        K_POLL_EVENT_STATIC_INITIALIZER(K_POLL_TYPE_SIGNAL, K_POLL_MODE_NOTIFY_ONLY, &control_ReportSignal, 0),
    };

    for(;;)
    {
        pollEvents[0].state = K_POLL_STATE_NOT_READY;
        pollEvents[1].state = K_POLL_STATE_NOT_READY;
        (void)k_poll(pollEvents, ARRAY_SIZE(pollEvents), K_MSEC(CONTROL_INPUT_CHECK_MILLISECONDS));
        control_handleWakeUp();
    }
}

void control_init(void)
{
    control_LampTestEnd = sys_timepoint_calc(K_MSEC(CONTROL_LAMP_TEST_MINIMUM_MILLISECONDS));
    control_ErrorLatch.errorCount = 0U;

    const struct physicalinterface_input_handlers inputHandlers = {
        .button = control_handleButton,
        .listeningFilter = control_handleListeningFilter,
        .volume = control_handleVolume,
    };

    if(physicalinterface_init(&inputHandlers) != 0)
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

    control_InitialAudioFault = audio_init(&audioHandlers);

    (void)k_thread_create(&control_ThreadData,
                          control_Stack,
                          K_THREAD_STACK_SIZEOF(control_Stack),
                          control_thread,
                          NULL,
                          NULL,
                          NULL,
                          CONTROL_THREAD_PRIORITY,
                          0,
                          K_FOREVER);

    (void)k_thread_name_set(&control_ThreadData, "control");
    k_thread_start(&control_ThreadData);
}

void control_completeStartup(void)
{
    const struct control_event event = {
        .type = CONTROL_EVENT_STARTUP_COMPLETED,
        .code = FEEDBACK_NONE,
    };

    (void)k_sleep(sys_timepoint_timeout(control_LampTestEnd));

    while(!control_postInputEvent(&event, K_FOREVER))
    {
        (void)k_sleep(K_MSEC(CONTROL_STARTUP_RETRY_MILLISECONDS));
    }
}

/** @} */
