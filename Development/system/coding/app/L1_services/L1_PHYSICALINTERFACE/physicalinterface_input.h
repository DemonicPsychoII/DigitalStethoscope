/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_PHYSICALINTERFACE
 * @{
 * @file
 * Pure-C switch decoding/debouncing and volume scaling with hysteresis.
 */

#ifndef L1_PHYSICALINTERFACE_INPUT_H
#define L1_PHYSICALINTERFACE_INPUT_H

#include <stdbool.h>
#include <stdint.h>

#include "physicalinterface.h"

#define PHYSICALINTERFACE_DEBOUNCE_MILLISECONDS               30   /**< P10: switch and button debounce (> 21 ms contact gap). */
#define PHYSICALINTERFACE_POTENTIOMETER_FULL_SCALE_MILLIVOLTS 3083 /**< P10: wiper voltage at 100 % volume. */
#define PHYSICALINTERFACE_VOLUME_HYSTERESIS_PERCENT           2    /**< Minimum step reported to suppress ADC noise. */

/** One reading of the listening-filter switch. */
struct physicalinterface_switch_sample
{
    bool isValid;
    enum physicalinterface_listening_filter filter;
};

/** Debounce state of the listening-filter switch. */
struct physicalinterface_switch_debounce
{
    struct physicalinterface_switch_sample stable;
    struct physicalinterface_switch_sample candidate;
    int64_t candidateSinceMilliseconds;
    bool isStableReported;
    bool hasCandidate;
};

/** Last reported volume. */
struct physicalinterface_volume_tracker
{
    uint8_t reportedPercent;
    enum physicalinterface_input_status reportedStatus;
    bool isReported;
};

/** @brief Decode the switch position from active-low contact levels (1 active, 0 inactive, <0 error). */
struct physicalinterface_switch_sample physicalinterface_decodeSwitch(int rawContactLevel, int murmurContactLevel, int bpmContactLevel);

/** @brief Reset the switch debounce state so the first stable reading is reported. */
void physicalinterface_resetSwitchDebounce(struct physicalinterface_switch_debounce *debounce);

/** @brief Feed one switch sample; returns true when debounce->stable changed and must be reported. */
bool physicalinterface_debounceSwitch(struct physicalinterface_switch_debounce *debounce, struct physicalinterface_switch_sample sample, int64_t nowMilliseconds);

/** @brief Scale wiper millivolts to clamped 0..100 % volume. */
uint8_t physicalinterface_volumePercentFromMillivolts(int32_t millivolts);

/** @brief Reset the volume tracker so the next reading is reported. */
void physicalinterface_resetVolumeTracker(struct physicalinterface_volume_tracker *tracker);

/** @brief Feed one volume reading; returns true when status, hysteresis, endpoints or max-gain threshold trigger a report. */
bool physicalinterface_trackVolume(struct physicalinterface_volume_tracker *tracker, enum physicalinterface_input_status status, int32_t millivolts);

#endif /* L1_PHYSICALINTERFACE_INPUT_H */

/** @} */
