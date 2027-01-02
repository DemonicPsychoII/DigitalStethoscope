#include "controls.h"

enum power_key_result pilot_power_key_sample(struct power_key *key, bool down, uint32_t now)
{
    if (!key->sampled) {
        key->first_press = now;
        key->sampled = true;
        if (!down) {
            return POWER_KEY_CANCEL;
        }
    }
    if (down && now - key->first_press >= POWER_ON_CANCEL_MS) {
        return POWER_KEY_CANCEL;
    }
    if (!down && !key->released) {
        key->release_since = now;
    }
    key->released = !down;
    uint32_t duration = (down ? now : key->release_since) - key->first_press;
    key->progress = duration >= POWER_ON_HOLD_MS ? 100U : duration * 100U / POWER_ON_HOLD_MS;
    if (!down && now - key->release_since >= 30U) {
        return duration >= POWER_ON_HOLD_MS ? POWER_KEY_ACCEPT : POWER_KEY_CANCEL;
    }
    return duration >= POWER_ON_HOLD_MS ? POWER_KEY_READY : POWER_KEY_WAIT;
}

void pilot_restore(struct pilot_device *device, struct pilot_controls *controls,
                   const uint8_t preferences[3])
{
    device->display.volume = 0;
    controls->enabled = false;
    bool valid = preferences[0] == 1U && preferences[1] <= 1U && preferences[2] <= 100U;
    device->display.rotated = valid && preferences[1];
    controls->last_volume = valid ? preferences[2] : 0U;
    controls->resume_volume = controls->last_volume < RESUME_LIMIT_PERCENT ?
                              controls->last_volume : RESUME_LIMIT_PERCENT;
}

void pilot_preferences(const struct pilot_device *device, const struct pilot_controls *controls,
                       uint8_t preferences[3])
{
    preferences[0] = 1U;
    preferences[1] = device->display.rotated ? 1U : 0U;
    preferences[2] = (uint8_t)controls->last_volume;
}

bool pilot_output_enabled(const struct pilot_device *device, const struct pilot_controls *controls)
{
    if (!device->inputs.headphones || !controls->enabled || device->display.volume == 0 ||
        device->warning || device->inputs.usb_inhibited) {
        return false;
    }
    if (device->mode == PILOT_DEMO || device->mode == PILOT_REPLAY) {
        return true;
    }
    return !device->inputs.external_power &&
           (device->mode == PILOT_LIVE || device->mode == PILOT_RECORD ||
            device->mode == PILOT_MEASURE);
}

bool pilot_apply_inputs(struct pilot_device *device, struct pilot_controls *controls,
                        const struct board_sample *sample, bool wireless, uint32_t now)
{
    enum pilot_mode previous = device->mode;
    uint32_t resets = device->visit_resets;
    /* A timeout can change the action while the first edge is still debouncing. */
    if (sample->key && (!controls->key.seen || !controls->key.candidate)) {
        controls->key_interaction = device->interaction;
    }
    device->now = now;
    bool plug_change = pilot_debounce(&controls->headphones, sample->jack,
                                      now, sample->jack ? 100U : 0U);
    bool plugged = controls->headphones.initialized && controls->headphones.value;
    bool power_changed = sample->external_power != device->inputs.external_power;
    bool power_fault = sample->charge_fault || sample->charging;
    bool acceptable = sample->external_power && !power_fault;
    /* Inhibit on the first invalid sample. Require 100 ms of both STAT lines high to resume. */
    pilot_debounce(&controls->usb_permitted, acceptable, now, acceptable ? 100U : 0U);
    bool inhibited = sample->external_power && !controls->usb_permitted.value;
    if (plug_change || !plugged || power_changed || inhibited) {
        controls->enabled = false;
    }
    struct pilot_inputs inputs = {
        .battery = sample->battery_percent,
        .charging = sample->charging,
        .external_power = sample->external_power,
        .usb_inhibited = inhibited,
        .low_battery = sample->battery_warning,
        .headphones = plugged,
        .wireless = wireless,
    };
    pilot_update_inputs(device, inputs);
    if (plug_change || power_changed || inhibited || device->warning) {
        device->display.volume = 0;
    }
    /* Charging is electrically inhibited in the P1 bench population. */
    if (pilot_debounce(&controls->fault, power_fault, now, 100U) && power_fault) {
        pilot_fault(device, "Charge fault");
    }
    bool invalid = sample->selected_filter < 0 || sample->selected_filter > 2;
    if (invalid && !controls->invalid) {
        controls->invalid_since = now;
    }
    controls->invalid = invalid;
    if (invalid && now - controls->invalid_since >= 1000U) {
        pilot_fault(device, "Check slider");
    }
    if (pilot_debounce(&controls->selector, sample->selected_filter, now, 30U) && !invalid) {
        pilot_filter(device, (unsigned)sample->selected_filter);
    }
    pilot_tick(device, now);
    if (pilot_debounce(&controls->key, sample->key, now, 30U)) {
        pilot_button(device, sample->key);
        if (sample->key) {
            device->pressed_interaction = controls->key_interaction;
        }
    }
    if (sample->detents && !device->warning) {
        unsigned old_volume = device->display.volume;
        pilot_turn(device, sample->detents);
        if (device->display.volume != old_volume) {
            if (!plugged || plug_change || power_changed || inhibited) {
                device->display.volume = 0;
            } else {
                if (device->display.volume > old_volume) {
                    if (!controls->enabled && device->display.volume < controls->resume_volume) {
                        device->display.volume = controls->resume_volume;
                    }
                    controls->enabled = true;
                }
                controls->resume_volume = 0;
                controls->last_volume = device->display.volume;
            }
        }
    }
    if (device->visit_resets != resets) {
        controls->enabled = false;
        controls->last_volume = 0;
        controls->resume_volume = 0;
        device->display.volume = 0;
    }
    if (device->mode == PILOT_FAULT || device->mode == PILOT_POWER_DOWN ||
        device->warning || !device->display.volume) {
        controls->enabled = false;
    }
    return previous == PILOT_MEASURE && device->mode == PILOT_ANALYZE;
}
