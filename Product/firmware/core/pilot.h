#ifndef B117_PILOT_H
#define B117_PILOT_H

#include <stdbool.h>
#include <stdint.h>
#include "audio_bpm.h"
#include "audio_processing.h"
#include "pilot_display.h"

#define PILOT_BLOCK_SAMPLES 64U
#define PILOT_SAMPLE_RATE 16000U
#define PILOT_CLIP_SAMPLES (10U * PILOT_SAMPLE_RATE)
#define PILOT_DEMO_COUNT 3U
#define PILOT_MENU_COUNT 5U
#define PILOT_DELIVERY_MS 10000U
#define PILOT_REPLAY_GRACE_MS 30000U
#define PILOT_FADE_SAMPLES (PILOT_SAMPLE_RATE / 4U)
#ifndef PILOT_IDLE_TIMEOUT_MS
#define PILOT_IDLE_TIMEOUT_MS 600000U
#endif

enum pilot_mode {
    PILOT_LIVE, PILOT_RECORD, PILOT_REPLAY, PILOT_DEMO, PILOT_ARMED,
    PILOT_MEASURE, PILOT_ANALYZE, PILOT_SEND, PILOT_RECEIPT, PILOT_REJECT,
    PILOT_PREFERENCES, PILOT_SETUP, PILOT_POWER_DOWN, PILOT_FAULT
};

enum pilot_request {
    PILOT_REQUEST_NONE, PILOT_REQUEST_SETUP, PILOT_REQUEST_MEASURE,
    PILOT_REQUEST_CANCEL, PILOT_REQUEST_DELIVER, PILOT_REQUEST_POWER_DOWN
};

struct pilot_inputs {
    unsigned battery;
    bool external_power;
    bool usb_inhibited;
    bool charging;
    bool headphones;
    bool wireless;
    bool low_battery;
};

struct pilot_action {
    enum pilot_request request;
    uint32_t identity;
    uint32_t stop_ms;
    unsigned bpm_tenths;
};

#define PILOT_LONGEST_LAG_MS 72U
#define PILOT_SHORTEST_LAG_MS 60U
#define PILOT_LAG_COUNT (PILOT_LONGEST_LAG_MS - PILOT_SHORTEST_LAG_MS + 1U)

struct pilot_interference {
    float history[PILOT_LONGEST_LAG_MS];
    float correlation[PILOT_LAG_COUNT];
    float energy[PILOT_LAG_COUNT];
    unsigned cursor, milliseconds, hold_seconds;
    bool previous_tonal;
};

struct pilot_device {
    struct pilot_inputs inputs;
    struct pilot_display display;
    struct pilot_interference interference;
    struct pilot_action action;
    enum pilot_mode mode;
    enum pilot_screen overlay;
    const char *reason;
    uint32_t now, mode_since, last_action, overlay_since, menu_since;
    uint32_t press_since, tap_since, stopped, elapsed_at_stop, identity, low_since;
    uint32_t interaction, pressed_interaction, visit_resets;
    uint32_t recording_samples, playhead, sampled, last_valid_sample;
    uint32_t erase_until, replay_left, fade_position;
    bool incremental_erasure;
    bool server_unavailable;
    unsigned preference;
    bool menu_open, pressed, pending_tap, warning, exhibition, connected_session;
    bool session_open, needs_reset, overlay_visible, request_inflight;
    unsigned trace_count;
    int32_t trace_peak, trace_range;
    int16_t *recording;
    const int16_t *clips[PILOT_DEMO_COUNT];
    struct audio_listening_paths paths;
    struct audio_bpm_session session;
    struct audio_bpm_signals signals;
    struct bpm_envelope_store store;
};

void pilot_init(struct pilot_device *device, int16_t *recording,
                const int16_t *const clips[PILOT_DEMO_COUNT], uint32_t now);
void pilot_tick(struct pilot_device *device, uint32_t now);
void pilot_update_inputs(struct pilot_device *device, struct pilot_inputs inputs);
void pilot_button(struct pilot_device *device, bool down);
void pilot_cancel_button(struct pilot_device *device);
void pilot_turn(struct pilot_device *device, int detents);
void pilot_filter(struct pilot_device *device, unsigned filter);
void pilot_tap(struct pilot_device *device);
void pilot_double_tap(struct pilot_device *device);
void pilot_setup_failed(struct pilot_device *device, const char *reason);
void pilot_setup_opened(struct pilot_device *device);
void pilot_visitor_reset(struct pilot_device *device);
void pilot_expire_replay(struct pilot_device *device);
void pilot_erase_step(struct pilot_device *device, uint32_t allowance);
void pilot_fault(struct pilot_device *device, const char *reason);
bool pilot_recording_active(const struct pilot_device *device);
void pilot_screen_snapshot(const struct pilot_device *device, struct pilot_display *screen);
bool pilot_take_action(struct pilot_device *device, struct pilot_action *out);
void pilot_delivery_result(struct pilot_device *device, uint32_t identity, bool accepted);
void pilot_abort_measurement(struct pilot_device *device, const char *reason);
bool pilot_clip_selected(const struct pilot_device *device);
bool pilot_audio_block(struct pilot_device *device, const int32_t microphone[PILOT_BLOCK_SAMPLES],
                       int32_t output[PILOT_BLOCK_SAMPLES]);
/** Consume the session signals under the producer lock, then run the worker on this snapshot. */
void pilot_collect_signals(struct pilot_device *device, struct audio_bpm_signals *pending);
void pilot_reports(struct pilot_device *device, const struct audio_bpm_reports *reports);
#endif
