/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_PHYSICALINTERFACE
 * @{
 * @file
 * Implementation of the input decoding of the L1_PHYSICALINTERFACE module.
 */

#include "physicalinterface_input.h"

#include "volume.h"

#define PHYSICALINTERFACE_FULL_VOLUME_PERCENT 100

struct physicalinterface_switch_sample physicalinterface_decodeSwitch(int rawContactLevel, int murmurContactLevel, int bpmContactLevel)
{
    if(rawContactLevel == 1)
    {
        return (struct physicalinterface_switch_sample){.isValid = true, .filter = PHYSICALINTERFACE_LISTENING_FILTER_RAW};
    }

    if(rawContactLevel == 0)
    {
        if((murmurContactLevel == 1) && (bpmContactLevel == 0))
        {
            return (struct physicalinterface_switch_sample){.isValid = true, .filter = PHYSICALINTERFACE_LISTENING_FILTER_MURMUR};
        }

        if((bpmContactLevel == 1) && (murmurContactLevel == 0))
        {
            return (struct physicalinterface_switch_sample){.isValid = true, .filter = PHYSICALINTERFACE_LISTENING_FILTER_BPM};
        }
    }

    return (struct physicalinterface_switch_sample){.isValid = false, .filter = PHYSICALINTERFACE_SAFE_LISTENING_FILTER};
}

void physicalinterface_resetSwitchDebounce(struct physicalinterface_switch_debounce *debounce)
{
    *debounce = (struct physicalinterface_switch_debounce){
        .stable = {.filter = PHYSICALINTERFACE_SAFE_LISTENING_FILTER},
        .candidate = {.filter = PHYSICALINTERFACE_SAFE_LISTENING_FILTER},
    };
}

bool physicalinterface_debounceSwitch(struct physicalinterface_switch_debounce *debounce, struct physicalinterface_switch_sample sample, int64_t nowMilliseconds)
{
    if(!debounce->hasCandidate || (sample.isValid != debounce->candidate.isValid) || (sample.filter != debounce->candidate.filter))
    {
        debounce->candidate = sample;
        debounce->candidateSinceMilliseconds = nowMilliseconds;
        debounce->hasCandidate = true;
    }

    if((nowMilliseconds - debounce->candidateSinceMilliseconds) < PHYSICALINTERFACE_DEBOUNCE_MILLISECONDS)
    {
        return false;
    }

    if(debounce->isStableReported && (debounce->candidate.isValid == debounce->stable.isValid) && (debounce->candidate.filter == debounce->stable.filter))
    {
        return false;
    }

    debounce->stable = debounce->candidate;
    debounce->isStableReported = true;
    return true;
}

uint8_t physicalinterface_volumePercentFromMillivolts(int32_t millivolts)
{
    if(millivolts <= 0)
    {
        return 0U;
    }

    if(millivolts >= PHYSICALINTERFACE_POTENTIOMETER_FULL_SCALE_MILLIVOLTS)
    {
        return PHYSICALINTERFACE_FULL_VOLUME_PERCENT;
    }

    return (uint8_t)((millivolts * PHYSICALINTERFACE_FULL_VOLUME_PERCENT) / PHYSICALINTERFACE_POTENTIOMETER_FULL_SCALE_MILLIVOLTS);
}

void physicalinterface_resetVolumeTracker(struct physicalinterface_volume_tracker *tracker)
{
    *tracker = (struct physicalinterface_volume_tracker){
        .reportedPercent = PHYSICALINTERFACE_SAFE_VOLUME_PERCENT,
        .reportedStatus = PHYSICALINTERFACE_INPUT_FAILED,
    };
}

bool physicalinterface_trackVolume(struct physicalinterface_volume_tracker *tracker, enum physicalinterface_input_status status, int32_t millivolts)
{
    const uint8_t percent = (status == PHYSICALINTERFACE_INPUT_VALID) ? physicalinterface_volumePercentFromMillivolts(millivolts) : PHYSICALINTERFACE_SAFE_VOLUME_PERCENT;
    bool isReportNeeded = !tracker->isReported || (status != tracker->reportedStatus);

    if(!isReportNeeded && (percent != tracker->reportedPercent))
    {
        const int32_t changePercent = (int32_t)percent - (int32_t)tracker->reportedPercent;

        isReportNeeded = (percent == 0U) ||
                         (percent == PHYSICALINTERFACE_FULL_VOLUME_PERCENT) ||
                         ((percent >= VOLUME_MAXIMUM_GAIN_PERCENT) != (tracker->reportedPercent >= VOLUME_MAXIMUM_GAIN_PERCENT)) ||
                         (changePercent >= PHYSICALINTERFACE_VOLUME_HYSTERESIS_PERCENT) ||
                         (changePercent <= -PHYSICALINTERFACE_VOLUME_HYSTERESIS_PERCENT);
    }

    if(isReportNeeded)
    {
        tracker->reportedPercent = percent;
        tracker->reportedStatus = status;
        tracker->isReported = true;
    }

    return isReportNeeded;
}

/** @} */
