/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_PHYSICALINTERFACE PHYSICALINTERFACE
 * @{
 * @file
 * Adapter for the button, listening-filter switch, volume potentiometer,
 * RGB status light and button light over Zephyr GPIO, ADC and LED strip drivers.
 */

#ifndef L1_PHYSICALINTERFACE_H
#define L1_PHYSICALINTERFACE_H

#include <stdint.h>

#include "feedback.h"

#define PHYSICALINTERFACE_SAFE_LISTENING_FILTER PHYSICALINTERFACE_LISTENING_FILTER_RAW /**< Filter reported on switch failure. */
#define PHYSICALINTERFACE_SAFE_VOLUME_PERCENT   0                                      /**< Volume reported on potentiometer failure or absence. */

/** Debounced Start/Stop button event. */
enum physicalinterface_button_event
{
    PHYSICALINTERFACE_BUTTON_SHORT_PRESS,
    PHYSICALINTERFACE_BUTTON_LONG_PRESS,
};

/** Position of the Raw/Murmur/BPM switch. */
enum physicalinterface_listening_filter
{
    PHYSICALINTERFACE_LISTENING_FILTER_RAW,
    PHYSICALINTERFACE_LISTENING_FILTER_MURMUR,
    PHYSICALINTERFACE_LISTENING_FILTER_BPM,
};

/** Whether an input reading can be used. */
enum physicalinterface_input_status
{
    PHYSICALINTERFACE_INPUT_VALID,
    PHYSICALINTERFACE_INPUT_FAILED,
    PHYSICALINTERFACE_INPUT_ABSENT,
};

/** Stable reading of the Raw/Murmur/BPM switch. */
struct physicalinterface_listening_filter_reading
{
    enum physicalinterface_listening_filter filter;
    enum physicalinterface_input_status status;
    int64_t timestampMilliseconds;
};

/** Reading of the volume potentiometer. */
struct physicalinterface_volume_reading
{
    uint8_t percent;
    enum physicalinterface_input_status status;
    int64_t timestampMilliseconds;
};

typedef void (*physicalinterface_button_handler)(enum physicalinterface_button_event event, int64_t timestampMilliseconds);
typedef void (*physicalinterface_listening_filter_handler)(const struct physicalinterface_listening_filter_reading *reading);
typedef void (*physicalinterface_volume_handler)(const struct physicalinterface_volume_reading *reading);

/** Receivers of the input events; none may be NULL. */
struct physicalinterface_input_handlers
{
    physicalinterface_button_handler button;
    physicalinterface_listening_filter_handler listeningFilter;
    physicalinterface_volume_handler volume;
};

/**
 * @brief Initialize both lights and start the button, switch and potentiometer inputs.
 * @return 0 on success, -ENODEV if a driver is not ready, or the first GPIO/ADC setup error.
 */
int physicalinterface_init(const struct physicalinterface_input_handlers *handlers);

/** @brief Show a catalogue code on the RGB status light and red button light without blocking. */
void physicalinterface_showFeedback(enum feedback_code code);

#endif /* L1_PHYSICALINTERFACE_H */

/** @} */
