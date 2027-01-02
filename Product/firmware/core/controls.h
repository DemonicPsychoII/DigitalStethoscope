#ifndef PILOT_CONTROLS_H
#define PILOT_CONTROLS_H

#include "encoder.h"
#include "pilot.h"

#define POWER_ON_HOLD_MS 2000U
#define POWER_ON_CANCEL_MS 7000U
#define RESUME_LIMIT_PERCENT 20U

enum power_key_result { POWER_KEY_WAIT, POWER_KEY_READY, POWER_KEY_ACCEPT, POWER_KEY_CANCEL };

struct power_key {
    bool sampled;
    bool released;
    uint32_t first_press;
    uint32_t release_since;
    unsigned progress;
};

enum power_key_result pilot_power_key_sample(struct power_key *key, bool down, uint32_t now);

struct board_sample {
    bool key;
    int detents;
    int leftDetents;
    int rightDetents;
    uint8_t expanderInputs;
    unsigned batteryMillivolts;
    bool batteryAvailable;
    bool external_power;
    bool jack;
    bool charging;
    bool charge_fault;
    bool battery_warning;
    unsigned battery_percent;
    int selected_filter;
};

struct pilot_controls {
    struct pilot_contact key;
    struct pilot_contact selector;
    struct pilot_contact headphones;
    struct pilot_contact fault;
    struct pilot_contact usb_permitted;
    uint32_t invalid_since;
    uint32_t key_interaction;
    bool invalid;
    bool enabled;
    unsigned last_volume;
    unsigned resume_volume;
};

/** Decode only a known, valid saved preference record. */
void pilot_restore(struct pilot_device *device, struct pilot_controls *controls,
                   const uint8_t preferences[3]);
void pilot_preferences(const struct pilot_device *device, const struct pilot_controls *controls,
                       uint8_t preferences[3]);

/** Apply one hardware sample. True requests the final BPM worker step after Stop. */
bool pilot_apply_inputs(struct pilot_device *device, struct pilot_controls *controls,
                        const struct board_sample *sample, bool wireless, uint32_t now);
bool pilot_output_enabled(const struct pilot_device *device, const struct pilot_controls *controls);
#endif
