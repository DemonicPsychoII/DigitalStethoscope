#include "schedule.h"

#define RADIO_STOP_TIMEOUT_MS 1500U

bool pilot_needs_audio(const struct pilot_device *device)
{
    if (device->warning || device->inputs.usb_inhibited) {
        return false;
    }
    return device->mode == PILOT_DEMO ||
        (!device->inputs.external_power && (device->mode == PILOT_LIVE ||
         device->mode == PILOT_RECORD || device->mode == PILOT_REPLAY ||
         device->mode == PILOT_MEASURE));
}

static bool needs_radio(const struct pilot_device *device)
{
    return !device->warning && (device->mode == PILOT_SETUP || device->mode == PILOT_ARMED);
}

static void consume_request(struct pilot_device *device, struct pilot_schedule *schedule)
{
    struct pilot_action action;
    if (pilot_take_action(device, &action)) {
        if (action.request == PILOT_REQUEST_SETUP) {
            schedule->setup_requested = true;
        } else if (action.request == PILOT_REQUEST_DELIVER) {
            schedule->delivery = action;
        }
    }
    if (device->mode != PILOT_SETUP) {
        schedule->setup_requested = false;
    }
    if (device->mode != PILOT_SEND || schedule->delivery.identity != device->identity) {
        schedule->delivery = (struct pilot_action){0};
    }
    if (device->mode != PILOT_SEND) {
        schedule->submitted_id = 0;
    }
}

enum pilot_operation pilot_next_operation(struct pilot_device *device,
    struct pilot_schedule *schedule, bool audio_active, bool radio_stopped)
{
    consume_request(device, schedule);
    if (schedule->radio == RADIO_PAUSING) {
        /* No new radio event is allowed until L2_COMMUNICATION confirms cancellation. */
        if (!radio_stopped) {
            if (device->now - schedule->radio_since >= RADIO_STOP_TIMEOUT_MS) {
                pilot_fault(device, "Wi-Fi busy");
            }
            return OPERATION_NONE;
        }
        schedule->radio = RADIO_PAUSED;
    }

    if (audio_active) {
        return pilot_needs_audio(device) ? OPERATION_NONE : OPERATION_STOP_AUDIO;
    }
    if (device->mode == PILOT_SEND && schedule->submitted_id) {
        return OPERATION_NONE;
    }
    if (device->mode == PILOT_SEND && schedule->delivery.request == PILOT_REQUEST_DELIVER) {
        if (schedule->radio == RADIO_PAUSED && device->inputs.wireless &&
            !device->inputs.external_power && !device->warning &&
            device->now - schedule->delivery.stop_ms < PILOT_DELIVERY_MS) {
            schedule->submitted_id = schedule->delivery.identity;
            return OPERATION_SUBMIT;
        }
        pilot_abort_measurement(device, "Send failed");
        return OPERATION_NONE;
    }
    if (needs_radio(device)) {
        if (schedule->radio != RADIO_ACTIVE) {
            schedule->radio = RADIO_ACTIVE;
            return OPERATION_RESUME_RADIO;
        }
        if (schedule->setup_requested) {
            schedule->setup_requested = false;
            return OPERATION_SETUP;
        }
        return OPERATION_NONE;
    }
    if (schedule->radio == RADIO_ACTIVE) {
        schedule->radio = RADIO_PAUSING;
        schedule->radio_since = device->now;
        return OPERATION_PAUSE_RADIO;
    }
    if (device->mode == PILOT_MEASURE && schedule->radio != RADIO_PAUSED) {
        pilot_abort_measurement(device, "No Wi-Fi");
        return OPERATION_NONE;
    }
    return pilot_needs_audio(device) ? OPERATION_START_AUDIO : OPERATION_NONE;
}
