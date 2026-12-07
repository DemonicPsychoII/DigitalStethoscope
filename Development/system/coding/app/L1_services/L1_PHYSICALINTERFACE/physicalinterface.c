/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_PHYSICALINTERFACE
 * @{
 * @file
 * Implementation of the L1_PHYSICALINTERFACE module (P10, P22).
 */

#include "physicalinterface.h"
#include "physicalinterface_input.h"

#include <errno.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/led_strip.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#define PHYSICALINTERFACE_RENDER_PERIOD_MILLISECONDS           20
#define PHYSICALINTERFACE_STATUS_LIGHT_NODE                    DT_NODELABEL(status_light)
#define PHYSICALINTERFACE_BUTTON_LONG_PRESS_MILLISECONDS       2000
#define PHYSICALINTERFACE_USER_NODE                            DT_PATH(zephyr_user)
#define PHYSICALINTERFACE_SWITCH_POLL_MILLISECONDS             10 /**< With 30 ms debounce, reports within ~40 ms (P10: <=100 ms). */
#define PHYSICALINTERFACE_SWITCH_SETTLE_MICROSECONDS           20 /**< Settling time after driving GPIO18 low. */
#define PHYSICALINTERFACE_VOLUME_POLL_MILLISECONDS             50 /**< Within P10 (<=100 ms). */
#define PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT              100
#define PHYSICALINTERFACE_IDLE_DIM_BRIGHTNESS_PERCENT          20   /**< P22: Idle dim brightness. */
#define PHYSICALINTERFACE_REJECTION_DIM_PERCENT                50   /**< Catalogue: input rejected dims by at least 50 %. */
#define PHYSICALINTERFACE_SLOW_BLINK_HALF_PERIOD_MILLISECONDS  1000 /**< P22: 0.5 Hz slow blink. */
#define PHYSICALINTERFACE_BREATHING_PERIOD_MILLISECONDS        3000 /**< P22: 3 s breathing. */
#define PHYSICALINTERFACE_QUICK_FLASH_HALF_PERIOD_MILLISECONDS 250  /**< P22: 2 Hz quick flashes. */
#define PHYSICALINTERFACE_QUICK_FLASH_COUNT                    3
#define PHYSICALINTERFACE_REJECTION_DIM_MILLISECONDS           250  /**< P22: input-rejected dimming. */
#define PHYSICALINTERFACE_CODE_BLINK_HALF_PERIOD_MILLISECONDS  250  /**< P22: 2 Hz error code blinks. */
#define PHYSICALINTERFACE_CODE_GROUP_PAUSE_MILLISECONDS        2000 /**< P22: dark pause between blink groups. */
#define PHYSICALINTERFACE_LONG_FLASH_MILLISECONDS              1000 /**< P22: 1 s acknowledgement flash. */
#define PHYSICALINTERFACE_HOLD_BLINK_HALF_PERIOD_MILLISECONDS  125  /**< 4 Hz accepted hold blink, distinct from 2 Hz error codes. */

enum physicalinterface_colour
{
    PHYSICALINTERFACE_COLOUR_OFF,
    PHYSICALINTERFACE_COLOUR_BLUE,
    PHYSICALINTERFACE_COLOUR_CYAN,
    PHYSICALINTERFACE_COLOUR_GREEN,
    PHYSICALINTERFACE_COLOUR_VIOLET,
    PHYSICALINTERFACE_COLOUR_WHITE,
};

enum physicalinterface_pattern
{
    PHYSICALINTERFACE_PATTERN_NO_CHANGE,
    PHYSICALINTERFACE_PATTERN_OFF,
    PHYSICALINTERFACE_PATTERN_STEADY,
    PHYSICALINTERFACE_PATTERN_STEADY_DIM,
    PHYSICALINTERFACE_PATTERN_BLINK_SLOW,
    PHYSICALINTERFACE_PATTERN_BREATHING_SLOW,
    PHYSICALINTERFACE_PATTERN_THREE_QUICK_FLASHES,
    PHYSICALINTERFACE_PATTERN_DIM_ONCE,
};

enum physicalinterface_button_light_pattern
{
    PHYSICALINTERFACE_BUTTON_LIGHT_NO_CHANGE,
    PHYSICALINTERFACE_BUTTON_LIGHT_OFF,
    PHYSICALINTERFACE_BUTTON_LIGHT_STEADY,
    PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,
    PHYSICALINTERFACE_BUTTON_LIGHT_LONG_FLASH_ONCE,
    PHYSICALINTERFACE_BUTTON_LIGHT_HOLD_BLINK,
};

struct physicalinterface_indication_row
{
    enum physicalinterface_colour colour;
    enum physicalinterface_pattern statusLightPattern;
    enum physicalinterface_button_light_pattern buttonLightPattern;
    uint8_t blinkCount;
};

struct physicalinterface_indication
{
    enum feedback_code shownCode;
    int64_t shownSinceMilliseconds;
    enum feedback_code pendingCode;
    bool hasPendingCode;
    bool isLongFlashActive;
    int64_t longFlashEndMilliseconds;
    int64_t rejectionDimEndMilliseconds;
    bool isButtonPressed;
    bool isHoldBlinkActive;
    int64_t holdBlinkSinceMilliseconds;
};

struct physicalinterface_indication_output
{
    enum physicalinterface_colour colour;
    uint32_t statusLightBrightnessPercent;
    bool isButtonLightOn;
    bool isAnimated;
};

/** Violet keeps red low because red is reserved for errors. */
static const struct led_rgb physicalinterface_ColourComponents[] = {
    [PHYSICALINTERFACE_COLOUR_OFF] = {.r = 0, .g = 0, .b = 0},
    [PHYSICALINTERFACE_COLOUR_BLUE] = {.r = 0, .g = 0, .b = 255},
    [PHYSICALINTERFACE_COLOUR_CYAN] = {.r = 0, .g = 255, .b = 255},
    [PHYSICALINTERFACE_COLOUR_GREEN] = {.r = 0, .g = 255, .b = 0},
    [PHYSICALINTERFACE_COLOUR_VIOLET] = {.r = 128, .g = 0, .b = 255},
    [PHYSICALINTERFACE_COLOUR_WHITE] = {.r = 255, .g = 255, .b = 255},
};

/* clang-format off */
static const struct physicalinterface_indication_row physicalinterface_IndicationRows[FEEDBACK_CODE_COUNT] = {
    [FEEDBACK_NONE]                        = {PHYSICALINTERFACE_COLOUR_OFF,    PHYSICALINTERFACE_PATTERN_OFF,                 PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_DELIVERY_SENDING]            = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_BREATHING_SLOW,      PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_DELIVERY_PENDING]            = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_BLINK_SLOW,          PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_DELIVERY_RECEIVED]           = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_THREE_QUICK_FLASHES, PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_DELIVERY_FAILURE]            = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      3},
    [FEEDBACK_DELIVERY_NOT_POSSIBLE]       = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      4},
    [FEEDBACK_SERVER_CONNECTION_FAILURE]   = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      1},
    [FEEDBACK_DEVICE_REGISTRATION_FAILURE] = {PHYSICALINTERFACE_COLOUR_BLUE,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      2},
    [FEEDBACK_LISTENING]                   = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_MEASUREMENT_RUNNING]         = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_BLINK_SLOW,          PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_MEASUREMENT_MINIMUM_REACHED] = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_ANALYSIS_RUNNING]            = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_BREATHING_SLOW,      PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_MICROPHONE_FAILURE]          = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      4},
    [FEEDBACK_AUDIO_WORKER_STALL]          = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      1},
    [FEEDBACK_AUDIO_OUTPUT_FAILURE]        = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      5},
    [FEEDBACK_HEART_RATE_WORKER_STALL]     = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      2},
    [FEEDBACK_MEASUREMENT_INVALID]         = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      3},
    [FEEDBACK_CONTROL_INPUT_FAILURE]       = {PHYSICALINTERFACE_COLOUR_CYAN,   PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      6},
    [FEEDBACK_IDLE]                        = {PHYSICALINTERFACE_COLOUR_GREEN,  PHYSICALINTERFACE_PATTERN_STEADY_DIM,          PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_WIFI_CONNECTING]             = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_BREATHING_SLOW,      PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_WIFI_CONNECTED]              = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_THREE_QUICK_FLASHES, PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_PORTAL_OPEN]                 = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_OFF,             0},
    [FEEDBACK_JOIN_FAILURE]                = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      3},
    [FEEDBACK_RECONNECT_FAILURE]           = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      4},
    [FEEDBACK_SCAN_FAILURE]                = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      2},
    [FEEDBACK_HOTSPOT_START_FAILURE]       = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      5},
    [FEEDBACK_WIFI_SETTINGS_SAVE_FAILURE]  = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      1},
    [FEEDBACK_WIFI_CLEANUP_FAILURE]        = {PHYSICALINTERFACE_COLOUR_VIOLET, PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      6},
    [FEEDBACK_STARTUP_RUNNING]             = {PHYSICALINTERFACE_COLOUR_WHITE,  PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_STEADY,          0},
    [FEEDBACK_SETTINGS_READ_FAILURE]       = {PHYSICALINTERFACE_COLOUR_WHITE,  PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      1},
    [FEEDBACK_SETTINGS_SAVE_FAILURE]       = {PHYSICALINTERFACE_COLOUR_WHITE,  PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      4},
    [FEEDBACK_STARTUP_FAILURE]             = {PHYSICALINTERFACE_COLOUR_WHITE,  PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      2},
    [FEEDBACK_RESET_UNEXPECTED]            = {PHYSICALINTERFACE_COLOUR_WHITE,  PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      3},
    [FEEDBACK_SESSION_CONTEXT_CHANGE]      = {PHYSICALINTERFACE_COLOUR_WHITE,  PHYSICALINTERFACE_PATTERN_STEADY,              PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE,      5},
    [FEEDBACK_INPUT_REJECTED]              = {PHYSICALINTERFACE_COLOUR_OFF,    PHYSICALINTERFACE_PATTERN_DIM_ONCE,            PHYSICALINTERFACE_BUTTON_LIGHT_NO_CHANGE,       0},
    [FEEDBACK_ERROR_ACKNOWLEDGED]          = {PHYSICALINTERFACE_COLOUR_OFF,    PHYSICALINTERFACE_PATTERN_NO_CHANGE,           PHYSICALINTERFACE_BUTTON_LIGHT_LONG_FLASH_ONCE, 0},
    [FEEDBACK_BUTTON_HOLD_ACKNOWLEDGED]    = {PHYSICALINTERFACE_COLOUR_OFF,    PHYSICALINTERFACE_PATTERN_NO_CHANGE,           PHYSICALINTERFACE_BUTTON_LIGHT_HOLD_BLINK,      0},
};
/* clang-format on */

static const struct device *const physicalinterface_StatusLightDevice = DEVICE_DT_GET(PHYSICALINTERFACE_STATUS_LIGHT_NODE);
static const struct gpio_dt_spec physicalinterface_Button = GPIO_DT_SPEC_GET(PHYSICALINTERFACE_USER_NODE, start_stop_button_gpios);
static const struct gpio_dt_spec physicalinterface_ButtonLight = GPIO_DT_SPEC_GET(PHYSICALINTERFACE_USER_NODE, start_stop_button_light_gpios);
static const struct gpio_dt_spec physicalinterface_RawContact = GPIO_DT_SPEC_GET_BY_IDX(PHYSICALINTERFACE_USER_NODE, listening_filter_switch_gpios, 0);
static const struct gpio_dt_spec physicalinterface_MurmurContact = GPIO_DT_SPEC_GET_BY_IDX(PHYSICALINTERFACE_USER_NODE, listening_filter_switch_gpios, 1);
static const struct gpio_dt_spec physicalinterface_BpmContact = GPIO_DT_SPEC_GET_BY_IDX(PHYSICALINTERFACE_USER_NODE, listening_filter_switch_gpios, 2);
static const struct adc_dt_spec physicalinterface_Potentiometer = ADC_DT_SPEC_GET(PHYSICALINTERFACE_USER_NODE);

static struct k_spinlock physicalinterface_IndicationLock;
static struct physicalinterface_indication physicalinterface_LightsIndication;
static struct k_work_delayable physicalinterface_LightsWork;
static struct led_rgb physicalinterface_ShownPixel;
static bool physicalinterface_IsPixelShown;
static bool physicalinterface_IsStatusLightReady;
static bool physicalinterface_IsButtonLightShownOn;
static bool physicalinterface_IsButtonLightLevelShown;
static bool physicalinterface_IsButtonLightReady;

static struct gpio_callback physicalinterface_ButtonEdgeCallback;
static struct k_work_delayable physicalinterface_ButtonDebounceWork;
static struct k_work_delayable physicalinterface_ButtonLongPressWork;
static struct physicalinterface_input_handlers physicalinterface_Handlers;
static bool physicalinterface_IsButtonPressed;
static bool physicalinterface_IsLongPressReported;

static struct k_work_delayable physicalinterface_SwitchPollWork;
static struct physicalinterface_switch_debounce physicalinterface_SwitchDebounce;
static bool physicalinterface_IsSwitchReady;

static struct k_work_delayable physicalinterface_VolumePollWork;
static struct physicalinterface_volume_tracker physicalinterface_VolumeTracker;
static bool physicalinterface_IsPotentiometerReady;

LOG_MODULE_REGISTER(physicalinterface, LOG_LEVEL_INF);

static void physicalinterface_applyIndication(struct physicalinterface_indication *indication, enum feedback_code code, int64_t nowMilliseconds)
{
    const struct physicalinterface_indication_row *row = &physicalinterface_IndicationRows[code];

    if(row->statusLightPattern == PHYSICALINTERFACE_PATTERN_DIM_ONCE)
    {
        indication->rejectionDimEndMilliseconds = nowMilliseconds + PHYSICALINTERFACE_REJECTION_DIM_MILLISECONDS;
        return;
    }

    if(row->buttonLightPattern == PHYSICALINTERFACE_BUTTON_LIGHT_HOLD_BLINK)
    {
        if(indication->isButtonPressed && !indication->isHoldBlinkActive)
        {
            indication->isHoldBlinkActive = true;
            indication->holdBlinkSinceMilliseconds = nowMilliseconds;
        }
        return;
    }

    if(row->buttonLightPattern == PHYSICALINTERFACE_BUTTON_LIGHT_LONG_FLASH_ONCE)
    {
        indication->isLongFlashActive = true;
        indication->longFlashEndMilliseconds = nowMilliseconds + PHYSICALINTERFACE_LONG_FLASH_MILLISECONDS;
        return;
    }

    if(indication->isLongFlashActive && (nowMilliseconds < indication->longFlashEndMilliseconds))
    {
        indication->pendingCode = code;
        indication->hasPendingCode = true;
        return;
    }

    indication->shownCode = code;
    indication->shownSinceMilliseconds = nowMilliseconds;
    indication->hasPendingCode = false;
    indication->isLongFlashActive = false;
}

static uint32_t physicalinterface_getStatusLightBrightnessPercent(enum physicalinterface_pattern pattern, int64_t elapsedMilliseconds, bool *isAnimated)
{
    *isAnimated = false;

    switch(pattern)
    {
    case PHYSICALINTERFACE_PATTERN_STEADY:
        return PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT;

    case PHYSICALINTERFACE_PATTERN_STEADY_DIM:
        return PHYSICALINTERFACE_IDLE_DIM_BRIGHTNESS_PERCENT;

    case PHYSICALINTERFACE_PATTERN_BLINK_SLOW:
        *isAnimated = true;
        return ((elapsedMilliseconds % (2 * PHYSICALINTERFACE_SLOW_BLINK_HALF_PERIOD_MILLISECONDS)) < PHYSICALINTERFACE_SLOW_BLINK_HALF_PERIOD_MILLISECONDS) ? PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT : 0U;

    case PHYSICALINTERFACE_PATTERN_BREATHING_SLOW:
    {
        const int64_t halfPeriodMilliseconds = PHYSICALINTERFACE_BREATHING_PERIOD_MILLISECONDS / 2;
        const int64_t phaseMilliseconds = elapsedMilliseconds % PHYSICALINTERFACE_BREATHING_PERIOD_MILLISECONDS;
        const int64_t distanceFromPeakMilliseconds = (phaseMilliseconds < halfPeriodMilliseconds) ? phaseMilliseconds : (PHYSICALINTERFACE_BREATHING_PERIOD_MILLISECONDS - phaseMilliseconds);

        *isAnimated = true;
        return (uint32_t)((distanceFromPeakMilliseconds * PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT) / halfPeriodMilliseconds);
    }

    case PHYSICALINTERFACE_PATTERN_THREE_QUICK_FLASHES:
        if(elapsedMilliseconds < (2 * PHYSICALINTERFACE_QUICK_FLASH_COUNT * PHYSICALINTERFACE_QUICK_FLASH_HALF_PERIOD_MILLISECONDS))
        {
            *isAnimated = true;
            return (((elapsedMilliseconds / PHYSICALINTERFACE_QUICK_FLASH_HALF_PERIOD_MILLISECONDS) % 2) == 0) ? PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT : 0U;
        }
        return 0U;

    default:
        return 0U;
    }
}

static bool physicalinterface_isButtonLightOn(const struct physicalinterface_indication_row *row, int64_t elapsedMilliseconds, bool *isAnimated)
{
    *isAnimated = false;

    if(row->buttonLightPattern == PHYSICALINTERFACE_BUTTON_LIGHT_STEADY)
    {
        return true;
    }

    if((row->buttonLightPattern == PHYSICALINTERFACE_BUTTON_LIGHT_BLINK_CODE) && (row->blinkCount > 0U))
    {
        const int64_t blinkGroupMilliseconds = ((2 * (int64_t)row->blinkCount) - 1) * PHYSICALINTERFACE_CODE_BLINK_HALF_PERIOD_MILLISECONDS;
        const int64_t phaseMilliseconds = elapsedMilliseconds % (blinkGroupMilliseconds + PHYSICALINTERFACE_CODE_GROUP_PAUSE_MILLISECONDS);

        *isAnimated = true;
        return (phaseMilliseconds < blinkGroupMilliseconds) && (((phaseMilliseconds / PHYSICALINTERFACE_CODE_BLINK_HALF_PERIOD_MILLISECONDS) % 2) == 0);
    }

    return false;
}

static struct physicalinterface_indication_output physicalinterface_renderIndication(struct physicalinterface_indication *indication, int64_t nowMilliseconds)
{
    struct physicalinterface_indication_output output = {0};
    bool isStatusLightAnimated = false;
    bool isButtonLightAnimated = false;

    if(indication->isLongFlashActive && (nowMilliseconds >= indication->longFlashEndMilliseconds))
    {
        indication->isLongFlashActive = false;

        if(indication->hasPendingCode)
        {
            indication->shownCode = indication->pendingCode;
            indication->shownSinceMilliseconds = indication->longFlashEndMilliseconds;
            indication->hasPendingCode = false;
        }
    }

    const struct physicalinterface_indication_row *row = &physicalinterface_IndicationRows[indication->shownCode];
    const int64_t elapsedMilliseconds = nowMilliseconds - indication->shownSinceMilliseconds;

    output.colour = row->colour;
    output.statusLightBrightnessPercent = physicalinterface_getStatusLightBrightnessPercent(row->statusLightPattern, elapsedMilliseconds, &isStatusLightAnimated);

    if(nowMilliseconds < indication->rejectionDimEndMilliseconds)
    {
        output.statusLightBrightnessPercent = (output.statusLightBrightnessPercent * PHYSICALINTERFACE_REJECTION_DIM_PERCENT) / PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT;
        isStatusLightAnimated = true;
    }

    if(indication->isButtonPressed && indication->isHoldBlinkActive)
    {
        output.isButtonLightOn = ((((nowMilliseconds - indication->holdBlinkSinceMilliseconds) / PHYSICALINTERFACE_HOLD_BLINK_HALF_PERIOD_MILLISECONDS) % 2) == 0);
        isButtonLightAnimated = true;
    }
    else if(indication->isButtonPressed)
    {
        output.isButtonLightOn = true;
    }
    else if(indication->isLongFlashActive)
    {
        output.isButtonLightOn = true;
        isButtonLightAnimated = true;
    }
    else
    {
        output.isButtonLightOn = physicalinterface_isButtonLightOn(row, elapsedMilliseconds, &isButtonLightAnimated);
    }

    output.isAnimated = isStatusLightAnimated || isButtonLightAnimated || indication->isLongFlashActive;
    return output;
}

static void physicalinterface_writeStatusLight(enum physicalinterface_colour colour, uint32_t brightnessPercent)
{
    const struct led_rgb *fullColour = &physicalinterface_ColourComponents[colour];
    struct led_rgb pixel = {
        .r = (uint8_t)((fullColour->r * brightnessPercent) / PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT),
        .g = (uint8_t)((fullColour->g * brightnessPercent) / PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT),
        .b = (uint8_t)((fullColour->b * brightnessPercent) / PHYSICALINTERFACE_FULL_BRIGHTNESS_PERCENT),
    };

    if(physicalinterface_IsPixelShown &&
       (pixel.r == physicalinterface_ShownPixel.r) &&
       (pixel.g == physicalinterface_ShownPixel.g) &&
       (pixel.b == physicalinterface_ShownPixel.b))
    {
        return;
    }

    const int result = led_strip_update_rgb(physicalinterface_StatusLightDevice, &pixel, 1);

    if(result != 0)
    {
        LOG_WRN("Status light update failed: %d", result);
        return;
    }

    physicalinterface_ShownPixel = pixel;
    physicalinterface_IsPixelShown = true;
}

static void physicalinterface_writeButtonLight(bool isOn)
{
    if(physicalinterface_IsButtonLightLevelShown && (isOn == physicalinterface_IsButtonLightShownOn))
    {
        return;
    }

    const int result = gpio_pin_set_dt(&physicalinterface_ButtonLight, isOn ? 1 : 0);

    if(result != 0)
    {
        LOG_WRN("Button light update failed: %d", result);
        return;
    }

    physicalinterface_IsButtonLightShownOn = isOn;
    physicalinterface_IsButtonLightLevelShown = true;
}

static void physicalinterface_updateLights(struct k_work *work)
{
    ARG_UNUSED(work);

    k_spinlock_key_t key = k_spin_lock(&physicalinterface_IndicationLock);
    const struct physicalinterface_indication_output output = physicalinterface_renderIndication(&physicalinterface_LightsIndication, k_uptime_get());
    k_spin_unlock(&physicalinterface_IndicationLock, key);

    if(physicalinterface_IsStatusLightReady)
    {
        physicalinterface_writeStatusLight(output.colour, output.statusLightBrightnessPercent);
    }

    if(physicalinterface_IsButtonLightReady)
    {
        physicalinterface_writeButtonLight(output.isButtonLightOn);
    }

    if(output.isAnimated)
    {
        (void)k_work_schedule(&physicalinterface_LightsWork, K_MSEC(PHYSICALINTERFACE_RENDER_PERIOD_MILLISECONDS));
    }
}

static int physicalinterface_initStatusLight(void)
{
    physicalinterface_IsStatusLightReady = device_is_ready(physicalinterface_StatusLightDevice);

    if(!physicalinterface_IsStatusLightReady)
    {
        LOG_ERR("Status light driver %s is not ready", physicalinterface_StatusLightDevice->name);
        return -ENODEV;
    }

    return 0;
}

static int physicalinterface_initButtonLight(void)
{
    if(!gpio_is_ready_dt(&physicalinterface_ButtonLight))
    {
        LOG_ERR("Button light GPIO port %s is not ready", physicalinterface_ButtonLight.port->name);
        physicalinterface_IsButtonLightReady = false;
        return -ENODEV;
    }

    const int result = gpio_pin_configure_dt(&physicalinterface_ButtonLight, GPIO_OUTPUT_INACTIVE);

    if(result != 0)
    {
        LOG_ERR("Button light output configuration failed: %d", result);
    }

    physicalinterface_IsButtonLightReady = (result == 0);
    return result;
}

static void physicalinterface_onButtonEdge(const struct device *port, struct gpio_callback *callback, gpio_port_pins_t pins)
{
    ARG_UNUSED(port);
    ARG_UNUSED(callback);
    ARG_UNUSED(pins);

    (void)k_work_reschedule(&physicalinterface_ButtonDebounceWork, K_MSEC(PHYSICALINTERFACE_DEBOUNCE_MILLISECONDS));
}

static void physicalinterface_debounceButton(struct k_work *work)
{
    ARG_UNUSED(work);

    const int level = gpio_pin_get_dt(&physicalinterface_Button);

    if(level < 0)
    {
        LOG_WRN("Button read failed: %d", level);
        return;
    }

    const bool isPressed = (level == 1);

    if(isPressed == physicalinterface_IsButtonPressed)
    {
        return;
    }

    physicalinterface_IsButtonPressed = isPressed;

    k_spinlock_key_t key = k_spin_lock(&physicalinterface_IndicationLock);
    physicalinterface_LightsIndication.isButtonPressed = isPressed;
    physicalinterface_LightsIndication.isHoldBlinkActive = false;
    k_spin_unlock(&physicalinterface_IndicationLock, key);
    (void)k_work_reschedule(&physicalinterface_LightsWork, K_NO_WAIT);

    if(isPressed)
    {
        physicalinterface_IsLongPressReported = false;
        (void)k_work_schedule(&physicalinterface_ButtonLongPressWork, K_MSEC(PHYSICALINTERFACE_BUTTON_LONG_PRESS_MILLISECONDS));
        return;
    }

    (void)k_work_cancel_delayable(&physicalinterface_ButtonLongPressWork);

    if(!physicalinterface_IsLongPressReported)
    {
        physicalinterface_Handlers.button(PHYSICALINTERFACE_BUTTON_SHORT_PRESS, k_uptime_get());
    }
}

static void physicalinterface_reportLongPress(struct k_work *work)
{
    ARG_UNUSED(work);

    if(physicalinterface_IsButtonPressed && !physicalinterface_IsLongPressReported)
    {
        physicalinterface_IsLongPressReported = true;
        physicalinterface_Handlers.button(PHYSICALINTERFACE_BUTTON_LONG_PRESS, k_uptime_get());
    }
}

static int physicalinterface_initButton(void)
{
    k_work_init_delayable(&physicalinterface_ButtonDebounceWork, physicalinterface_debounceButton);
    k_work_init_delayable(&physicalinterface_ButtonLongPressWork, physicalinterface_reportLongPress);

    if(!gpio_is_ready_dt(&physicalinterface_Button))
    {
        LOG_ERR("Button GPIO port %s is not ready", physicalinterface_Button.port->name);
        return -ENODEV;
    }

    int result = gpio_pin_configure_dt(&physicalinterface_Button, GPIO_INPUT);

    if(result != 0)
    {
        LOG_ERR("Button input configuration failed: %d", result);
        return result;
    }

    /* A press already held at boot is the baseline, not an event. */
    physicalinterface_IsButtonPressed = (gpio_pin_get_dt(&physicalinterface_Button) == 1);
    physicalinterface_IsLongPressReported = physicalinterface_IsButtonPressed;

    gpio_init_callback(&physicalinterface_ButtonEdgeCallback, physicalinterface_onButtonEdge, BIT(physicalinterface_Button.pin));

    result = gpio_add_callback_dt(&physicalinterface_Button, &physicalinterface_ButtonEdgeCallback);

    if(result != 0)
    {
        LOG_ERR("Button callback registration failed: %d", result);
        return result;
    }

    result = gpio_pin_interrupt_configure_dt(&physicalinterface_Button, GPIO_INT_EDGE_BOTH);

    if(result != 0)
    {
        LOG_ERR("Button interrupt configuration failed: %d", result);
    }

    return result;
}

static struct physicalinterface_switch_sample physicalinterface_readSwitch(void)
{
    int rawContactLevel = physicalinterface_IsSwitchReady ? gpio_pin_get_dt(&physicalinterface_RawContact) : -ENODEV;
    int murmurContactLevel = -ENODEV;
    int bpmContactLevel = -ENODEV;

    if(rawContactLevel == 0)
    {
        /* Drive GPIO18 only low so a contact to ground cannot short a driven high level. */
        if(gpio_pin_configure_dt(&physicalinterface_RawContact, GPIO_OUTPUT_ACTIVE) == 0)
        {
            k_busy_wait(PHYSICALINTERFACE_SWITCH_SETTLE_MICROSECONDS);
            murmurContactLevel = gpio_pin_get_dt(&physicalinterface_MurmurContact);
            bpmContactLevel = gpio_pin_get_dt(&physicalinterface_BpmContact);
        }

        const int releaseResult = gpio_pin_configure_dt(&physicalinterface_RawContact, GPIO_INPUT);

        if(releaseResult != 0)
        {
            murmurContactLevel = releaseResult;
        }
    }

    return physicalinterface_decodeSwitch(rawContactLevel, murmurContactLevel, bpmContactLevel);
}

static void physicalinterface_pollSwitch(struct k_work *work)
{
    ARG_UNUSED(work);

    const struct physicalinterface_switch_sample sample = physicalinterface_readSwitch();
    const int64_t nowMilliseconds = k_uptime_get();

    if(physicalinterface_debounceSwitch(&physicalinterface_SwitchDebounce, sample, nowMilliseconds))
    {
        const struct physicalinterface_listening_filter_reading reading = {
            .filter = physicalinterface_SwitchDebounce.stable.filter,
            .status = physicalinterface_SwitchDebounce.stable.isValid ? PHYSICALINTERFACE_INPUT_VALID : PHYSICALINTERFACE_INPUT_FAILED,
            .timestampMilliseconds = nowMilliseconds,
        };

        physicalinterface_Handlers.listeningFilter(&reading);
    }

    (void)k_work_schedule(&physicalinterface_SwitchPollWork, K_MSEC(PHYSICALINTERFACE_SWITCH_POLL_MILLISECONDS));
}

static int physicalinterface_initSwitch(void)
{
    const struct gpio_dt_spec *contacts[] = {&physicalinterface_RawContact, &physicalinterface_MurmurContact, &physicalinterface_BpmContact};
    int result = 0;

    physicalinterface_resetSwitchDebounce(&physicalinterface_SwitchDebounce);
    k_work_init_delayable(&physicalinterface_SwitchPollWork, physicalinterface_pollSwitch);

    for(size_t index = 0U; index < ARRAY_SIZE(contacts); index++)
    {
        if(!gpio_is_ready_dt(contacts[index]))
        {
            LOG_ERR("Switch GPIO port %s is not ready", contacts[index]->port->name);
            result = -ENODEV;
            break;
        }

        result = gpio_pin_configure_dt(contacts[index], GPIO_INPUT);

        if(result != 0)
        {
            LOG_ERR("Switch input %u configuration failed: %d", contacts[index]->pin, result);
            break;
        }
    }

    physicalinterface_IsSwitchReady = (result == 0);
    (void)k_work_schedule(&physicalinterface_SwitchPollWork, K_NO_WAIT);
    return result;
}

static int physicalinterface_readPotentiometerMillivolts(int32_t *millivolts)
{
    if(!physicalinterface_IsPotentiometerReady)
    {
        return -ENODEV;
    }

    int16_t sample = 0;
    struct adc_sequence sequence = {.buffer = &sample, .buffer_size = sizeof(sample)};
    int result = adc_sequence_init_dt(&physicalinterface_Potentiometer, &sequence);

    if(result != 0)
    {
        return result;
    }

    result = adc_read_dt(&physicalinterface_Potentiometer, &sequence);

    if(result != 0)
    {
        return result;
    }

    *millivolts = sample;
    return adc_raw_to_millivolts_dt(&physicalinterface_Potentiometer, millivolts);
}

static void physicalinterface_pollVolume(struct k_work *work)
{
    ARG_UNUSED(work);

    const bool isFitted = IS_ENABLED(CONFIG_PHYSICALINTERFACE_VOLUME_POTENTIOMETER_FITTED);
    int32_t millivolts = 0;
    const int result = isFitted ? physicalinterface_readPotentiometerMillivolts(&millivolts) : 0;
    const int64_t nowMilliseconds = k_uptime_get();
    enum physicalinterface_input_status status = PHYSICALINTERFACE_INPUT_ABSENT;

    if(isFitted)
    {
        status = (result == 0) ? PHYSICALINTERFACE_INPUT_VALID : PHYSICALINTERFACE_INPUT_FAILED;
    }

    if(physicalinterface_trackVolume(&physicalinterface_VolumeTracker, status, millivolts))
    {
        if(status == PHYSICALINTERFACE_INPUT_FAILED)
        {
            LOG_WRN("Potentiometer read failed: %d", result);
        }

        const struct physicalinterface_volume_reading reading = {
            .percent = physicalinterface_VolumeTracker.reportedPercent,
            .status = physicalinterface_VolumeTracker.reportedStatus,
            .timestampMilliseconds = nowMilliseconds,
        };

        physicalinterface_Handlers.volume(&reading);
    }

    if(isFitted)
    {
        (void)k_work_schedule(&physicalinterface_VolumePollWork, K_MSEC(PHYSICALINTERFACE_VOLUME_POLL_MILLISECONDS));
    }
}

static int physicalinterface_initPotentiometer(void)
{
    int result = 0;

    physicalinterface_resetVolumeTracker(&physicalinterface_VolumeTracker);
    k_work_init_delayable(&physicalinterface_VolumePollWork, physicalinterface_pollVolume);

    if(IS_ENABLED(CONFIG_PHYSICALINTERFACE_VOLUME_POTENTIOMETER_FITTED))
    {
        if(!adc_is_ready_dt(&physicalinterface_Potentiometer))
        {
            LOG_ERR("Potentiometer ADC %s is not ready", physicalinterface_Potentiometer.dev->name);
            result = -ENODEV;
        }
        else
        {
            result = adc_channel_setup_dt(&physicalinterface_Potentiometer);

            if(result != 0)
            {
                LOG_ERR("Potentiometer ADC channel setup failed: %d", result);
            }
        }
    }

    physicalinterface_IsPotentiometerReady = IS_ENABLED(CONFIG_PHYSICALINTERFACE_VOLUME_POTENTIOMETER_FITTED) && (result == 0);
    (void)k_work_schedule(&physicalinterface_VolumePollWork, K_NO_WAIT);
    return result;
}

void physicalinterface_showFeedback(enum feedback_code code)
{
    if(((int)code < (int)FEEDBACK_NONE) || ((int)code >= (int)FEEDBACK_CODE_COUNT))
    {
        LOG_WRN("Unknown feedback code %d", code);
        return;
    }

    if(!physicalinterface_IsStatusLightReady && !physicalinterface_IsButtonLightReady)
    {
        return;
    }

    k_spinlock_key_t key = k_spin_lock(&physicalinterface_IndicationLock);
    physicalinterface_applyIndication(&physicalinterface_LightsIndication, code, k_uptime_get());
    k_spin_unlock(&physicalinterface_IndicationLock, key);
    (void)k_work_reschedule(&physicalinterface_LightsWork, K_NO_WAIT);
}

int physicalinterface_init(const struct physicalinterface_input_handlers *handlers)
{
    physicalinterface_Handlers = *handlers;
    physicalinterface_LightsIndication = (struct physicalinterface_indication){0};
    k_work_init_delayable(&physicalinterface_LightsWork, physicalinterface_updateLights);

    const int results[] = {
        physicalinterface_initStatusLight(),
        physicalinterface_initButtonLight(),
        physicalinterface_initButton(),
        physicalinterface_initSwitch(),
        physicalinterface_initPotentiometer(),
    };

    physicalinterface_showFeedback(FEEDBACK_NONE);

    for(size_t index = 0U; index < ARRAY_SIZE(results); index++)
    {
        if(results[index] != 0)
        {
            return results[index];
        }
    }

    return 0;
}

/** @} */
