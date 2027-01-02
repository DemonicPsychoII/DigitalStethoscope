#include "pilot.h"
#include <limits.h>
#include <string.h>

#define DOUBLE_TAP_MS 300U
#define MENU_TIMEOUT_MS 5000U
#define WIFI_HOLD_MS 2000U
#define OFF_HOLD_MS 5000U
#define WARNING_MS 5000U
#define CONFIDENCE_AGE_SAMPLES (PILOT_SAMPLE_RATE * 2U)

static unsigned clamp_percent(int value)
{
    return value < 0 ? 0U : value > 100 ? 100U : (unsigned)value;
}

void pilot_erase_step(struct pilot_device *device, uint32_t allowance)
{
    volatile int16_t *samples = device->recording;
    /* Erase from the tail. A new recording overwrites the head in sample order. */
    while (allowance && device->erase_until > device->recording_samples) {
        samples[--device->erase_until] = 0;
        --allowance;
    }
    if (device->erase_until <= device->recording_samples) {
        device->erase_until = 0;
    }
}

static void clear_recording(struct pilot_device *device)
{
    if (device->recording_samples > device->erase_until) {
        device->erase_until = device->recording_samples;
    }
    device->recording_samples = 0;
    device->playhead = 0;
    if (!device->incremental_erasure) {
        pilot_erase_step(device, PILOT_CLIP_SAMPLES);
    }
}

void pilot_expire_replay(struct pilot_device *device)
{
    if (device->mode == PILOT_LIVE) {
        clear_recording(device);
    }
}

static void request(struct pilot_device *device, enum pilot_request action)
{
    device->action = (struct pilot_action) {
        .request = action,
        .identity = device->identity,
        .stop_ms = device->stopped,
        .bpm_tenths = action == PILOT_REQUEST_DELIVER ? device->display.bpm_tenths : 0U,
    };
}

static void clear_estimate(struct pilot_device *device)
{
    device->display.bpm_tenths = 0;
    device->display.confidence = 0;
    device->last_valid_sample = 0;
}

static void change_interaction(struct pilot_device *device)
{
    /* A release or delayed tap belongs only to the selection that received the press. */
    ++device->interaction;
    device->pending_tap = false;
}

static void enter(struct pilot_device *device, enum pilot_mode mode, const char *reason)
{
    if (device->mode == PILOT_REPLAY && mode == PILOT_LIVE && device->recording_samples) {
        device->replay_left = device->now;
    } else if (mode != PILOT_REPLAY && mode != PILOT_RECORD && mode != PILOT_LIVE &&
               device->recording_samples) {
        clear_recording(device);
    }
    device->mode = mode;
    device->reason = reason;
    device->mode_since = device->now;
    change_interaction(device);
    device->menu_open = false;
    device->overlay_visible = false;
    if (mode == PILOT_ANALYZE || mode == PILOT_SEND || mode == PILOT_RECEIPT) {
        return;
    }
    memset(&device->paths, 0, sizeof(device->paths));
    memset(&device->session, 0, sizeof(device->session));
    memset(&device->interference, 0, sizeof(device->interference));
    if (device->sampled) {
        /* The estimator can still be finishing a cancelled window. */
        for (unsigned index = 0; index < BPM_STORE_SIZE; ++index) {
            atomic_store_explicit(&device->store.values[index], 0U, memory_order_relaxed);
        }
    }
    device->fade_position = 0;
    device->connected_session = (mode == PILOT_MEASURE);
    device->session_open = false;
    device->sampled = 0;
    device->needs_reset = true;
    device->playhead = 0;
    clear_estimate(device);
    device->identity++;
    if (device->identity == 0) {
        device->identity++;
    }
    memset(device->display.waveform, 0, sizeof(device->display.waveform));
    device->trace_count = 0;
    device->trace_peak = 0;
    device->trace_range = 128;
}

void pilot_init(struct pilot_device *device, int16_t *recording,
                const int16_t *const clips[PILOT_DEMO_COUNT], uint32_t now)
{
    memset(device, 0, sizeof(*device));
    device->now = now;
    device->last_action = now;
    device->display.volume = 25;
    device->recording = recording;
    memset(recording, 0, PILOT_CLIP_SAMPLES * sizeof(*recording));
    for (unsigned index = 0; index < PILOT_DEMO_COUNT; ++index) {
        device->clips[index] = clips[index];
    }
    enter(device, PILOT_LIVE, NULL);
}

static bool powered(const struct pilot_device *device)
{
    return device->mode != PILOT_FAULT && device->mode != PILOT_POWER_DOWN;
}

static bool busy(const struct pilot_device *device)
{
    return device->mode == PILOT_MEASURE || device->mode == PILOT_ANALYZE ||
           device->mode == PILOT_SEND;
}

static void cancel_request(struct pilot_device *device)
{
    if (device->connected_session || device->mode == PILOT_SETUP ||
        device->action.request == PILOT_REQUEST_SETUP) {
        request(device, PILOT_REQUEST_CANCEL);
    }
    device->request_inflight = false;
}

void pilot_setup_failed(struct pilot_device *device, const char *reason)
{
    if (device->mode == PILOT_SETUP || device->mode == PILOT_ARMED) {
        cancel_request(device);
        enter(device, PILOT_REJECT, reason);
    }
}

void pilot_setup_opened(struct pilot_device *device)
{
    if (device->mode == PILOT_LIVE && !device->warning) {
        clear_recording(device);
        enter(device, PILOT_SETUP, NULL);
        device->request_inflight = false;
    }
}

void pilot_visitor_reset(struct pilot_device *device)
{
    if (!powered(device)) {
        return;
    }
    cancel_request(device);
    clear_recording(device);
    device->display.volume = 25;
    device->display.demo = 0;
    device->last_action = device->now;
    enter(device, PILOT_LIVE, NULL);
}

void pilot_fault(struct pilot_device *device, const char *reason)
{
    if (!powered(device)) {
        return;
    }
    cancel_request(device);
    clear_recording(device);
    device->display.volume = 0;
    enter(device, PILOT_FAULT, reason);
}

static void shutdown(struct pilot_device *device)
{
    clear_recording(device);
    device->display.volume = 0;
    enter(device, PILOT_POWER_DOWN, NULL);
    request(device, PILOT_REQUEST_POWER_DOWN);
}

void pilot_abort_measurement(struct pilot_device *device, const char *reason)
{
    if (busy(device)) {
        cancel_request(device);
        enter(device, PILOT_REJECT, reason);
    }
}

static void reset_output(struct pilot_device *device)
{
    /* The limiter queues a block after gain. Keep the independent analysis filter running. */
    struct audio_listening_paths *paths = &device->paths;
    memset(paths->limiterDelaySamples, 0, sizeof(paths->limiterDelaySamples));
    paths->limiterDelayPeak = 0.0f;
    paths->limiterEnvelope = 0.0f;
    paths->limiterGain = 1.0f;
    paths->appliedListeningGain = 0.0f;
    paths->hasAppliedListeningGain = false;
    device->fade_position = 0;
}

void pilot_update_inputs(struct pilot_device *device, struct pilot_inputs inputs)
{
    bool was_plugged = device->inputs.headphones;
    bool power_changed = inputs.external_power != device->inputs.external_power;
    if (power_changed || (was_plugged && !inputs.headphones) ||
        (inputs.usb_inhibited && !device->inputs.usb_inhibited)) {
        reset_output(device);
    }
    device->inputs = inputs;
    if (!powered(device)) {
        return;
    }
    if (inputs.external_power) {
        if (busy(device)) {
            pilot_abort_measurement(device, "Remove USB");
        } else if (device->mode == PILOT_RECORD || device->mode == PILOT_ARMED ||
                   device->mode == PILOT_REPLAY) {
            clear_recording(device);
            enter(device, PILOT_REJECT, "Remove USB");
        }
    } else {
        device->exhibition = false;
    }
    if (power_changed && device->mode == PILOT_LIVE) {
        clear_recording(device);
        enter(device, PILOT_LIVE, NULL);
    }
    if (was_plugged && !inputs.headphones) {
        device->display.volume = 0;
        if (device->mode != PILOT_DEMO && device->mode != PILOT_SETUP) {
            pilot_visitor_reset(device);
            device->display.volume = 0;
        }
    }
    if (!inputs.wireless && device->mode == PILOT_SEND) {
        pilot_abort_measurement(device, "Unconfirmed");
    }
    if (inputs.wireless && device->mode == PILOT_SETUP &&
        device->action.request != PILOT_REQUEST_SETUP && !device->request_inflight) {
        enter(device, PILOT_LIVE, NULL);
    }
    if (inputs.low_battery && !inputs.external_power) {
        if (!device->warning) {
            device->low_since = device->now;
            device->warning = true;
            reset_output(device);
            change_interaction(device);
            if (busy(device)) {
                pilot_abort_measurement(device, "Battery low");
            } else if (device->mode == PILOT_RECORD || device->mode == PILOT_REPLAY ||
                       device->mode == PILOT_LIVE || device->mode == PILOT_ARMED) {
                clear_recording(device);
                enter(device, PILOT_LIVE, NULL);
            }
        }
    } else {
        device->warning = false;
    }
}

static void overlay(struct pilot_device *device, enum pilot_screen screen)
{
    device->overlay = screen;
    device->overlay_visible = true;
    device->overlay_since = device->now;
}

void pilot_turn(struct pilot_device *device, int detents)
{
    if (!powered(device) || device->warning || detents == 0) {
        return;
    }
    device->last_action = device->now;
    if (device->menu_open) {
        change_interaction(device);
        int count = PILOT_MENU_COUNT;
        device->display.menu = ((int)device->display.menu + detents % count + count) % count;
        device->menu_since = device->now;
    } else if (device->mode == PILOT_PREFERENCES) {
        change_interaction(device);
        device->preference = ((int)device->preference + detents % 4 + 4) % 4;
    } else if (device->mode != PILOT_SETUP && device->mode != PILOT_SEND &&
               device->mode != PILOT_ANALYZE) {
        int change = detents > 34 ? 100 : detents < -34 ? -100 : detents * 3;
        device->display.volume = clamp_percent((int)device->display.volume + change);
        if (!device->display.volume) {
            reset_output(device);
        }
        overlay(device, SCREEN_VOLUME);
    }
}

void pilot_filter(struct pilot_device *device, unsigned filter)
{
    if (!powered(device) || filter > 2 || device->display.filter == filter) {
        return;
    }
    device->last_action = device->now;
    device->display.filter = filter;
    if (!device->menu_open && device->mode != PILOT_PREFERENCES) {
        overlay(device, SCREEN_FILTER);
    }
}

void pilot_double_tap(struct pilot_device *device)
{
    device->last_action = device->now;
    device->pending_tap = false;
    if (!powered(device) || device->warning || busy(device) || device->mode == PILOT_RECORD ||
        device->mode == PILOT_SETUP) {
        return;
    }
    change_interaction(device);
    device->menu_open = !device->menu_open;
    device->overlay_visible = false;
    device->display.menu = 0;
    device->menu_since = device->now;
}

static void choose_menu(struct pilot_device *device)
{
    switch (device->display.menu) {
    case 0:
        clear_recording(device);
        enter(device, PILOT_LIVE, NULL);
        break;
    case 1:
        if (device->recording_samples) {
            enter(device, PILOT_REPLAY, NULL);
        } else {
            enter(device, PILOT_REJECT, "No clip");
        }
        break;
    case 2:
        clear_recording(device);
        device->display.demo = 0;
        enter(device, PILOT_DEMO, NULL);
        break;
    case 3:
        if (device->inputs.external_power) {
            enter(device, PILOT_REJECT, "Remove USB");
        } else {
            enter(device, PILOT_ARMED, NULL);
        }
        break;
    case 4:
        device->preference = 0;
        enter(device, PILOT_PREFERENCES, NULL);
        break;
    }
}

static void choose_preference(struct pilot_device *device)
{
    switch (device->preference) {
    case 0:
        device->display.rotated = !device->display.rotated;
        break;
    case 1:
        if (!device->inputs.external_power) {
            enter(device, PILOT_REJECT, "USB needed");
            return;
        }
        device->exhibition = !device->exhibition;
        break;
    case 2:
        ++device->visit_resets;
        pilot_visitor_reset(device);
        return;
    default:
        break;
    }
    enter(device, PILOT_LIVE, NULL);
}

void pilot_tap(struct pilot_device *device)
{
    device->last_action = device->now;
    device->pending_tap = false;
    if (!powered(device) || device->warning) {
        return;
    }
    if (device->menu_open) {
        choose_menu(device);
        return;
    }
    switch (device->mode) {
    case PILOT_LIVE:
        if (device->inputs.external_power) {
            enter(device, PILOT_REJECT, "Remove USB");
        } else {
            clear_recording(device);
            enter(device, PILOT_RECORD, NULL);
        }
        break;
    case PILOT_RECORD:
        enter(device, device->recording_samples ? PILOT_REPLAY : PILOT_LIVE, NULL);
        break;
    case PILOT_DEMO:
        device->display.demo = (device->display.demo + 1U) % PILOT_DEMO_COUNT;
        enter(device, PILOT_DEMO, NULL);
        break;
    case PILOT_ARMED:
        if (device->inputs.external_power || !device->inputs.wireless || device->server_unavailable) {
            enter(device, PILOT_REJECT, device->inputs.external_power ? "Remove USB" :
                  !device->inputs.wireless ? "No Wi-Fi" : "Server busy");
        } else {
            clear_recording(device);
            enter(device, PILOT_MEASURE, NULL);
            request(device, PILOT_REQUEST_MEASURE);
        }
        break;
    case PILOT_MEASURE:
        if (!device->session_open) {
            pilot_abort_measurement(device, "Too short");
        } else {
            device->stopped = device->now;
            device->elapsed_at_stop = device->now - device->mode_since;
            enter(device, PILOT_ANALYZE, NULL);
            audio_endBpmSession(&device->session, &device->signals);
            device->session_open = false;
        }
        break;
    case PILOT_ANALYZE:
        pilot_abort_measurement(device, "Cancelled");
        break;
    case PILOT_SEND:
        /* A submitted write can commit even if the operator stops waiting. */
        pilot_abort_measurement(device, "Unconfirmed");
        break;
    case PILOT_PREFERENCES:
        choose_preference(device);
        break;
    case PILOT_SETUP:
        cancel_request(device);
        enter(device, PILOT_LIVE, NULL);
        break;
    case PILOT_RECEIPT:
    case PILOT_REJECT:
    case PILOT_REPLAY:
        enter(device, PILOT_LIVE, NULL);
        break;
    default:
        break;
    }
}

void pilot_cancel_button(struct pilot_device *device)
{
    device->pending_tap = false;
    device->pressed = false;
}

void pilot_button(struct pilot_device *device, bool down)
{
    if (device->pressed == down || device->mode == PILOT_POWER_DOWN) {
        return;
    }
    device->pressed = down;
    device->last_action = device->now;
    if (down) {
        device->pressed_interaction = device->interaction;
        device->press_since = device->now;
        return;
    }
    uint32_t duration = device->now - device->press_since;
    if (duration >= OFF_HOLD_MS) {
        shutdown(device);
    } else if (device->pressed_interaction != device->interaction) {
        device->pending_tap = false;
    } else if (duration >= WIFI_HOLD_MS) {
        device->pending_tap = false;
        if (device->mode == PILOT_LIVE && !device->menu_open && !device->warning) {
            clear_recording(device);
            enter(device, PILOT_SETUP, NULL);
            request(device, PILOT_REQUEST_SETUP);
        }
    } else if (powered(device)) {
        if (device->pending_tap && device->press_since - device->tap_since < DOUBLE_TAP_MS) {
            pilot_double_tap(device);
        } else if (device->mode == PILOT_RECORD || busy(device)) {
            pilot_tap(device);
        } else {
            device->tap_since = device->now;
            device->pending_tap = true;
        }
    }
}

void pilot_tick(struct pilot_device *device, uint32_t now)
{
    device->now = now;
    if (device->mode == PILOT_POWER_DOWN) {
        return;
    }
    if (device->pressed && (now - device->press_since) >= OFF_HOLD_MS) {
        shutdown(device);
        return;
    }
    if (!powered(device)) {
        return;
    }
    if (device->mode == PILOT_LIVE && device->recording_samples &&
        now - device->replay_left >= PILOT_REPLAY_GRACE_MS) {
        pilot_expire_replay(device);
    }
    if (device->warning && (now - device->low_since) >= WARNING_MS) {
        shutdown(device);
        return;
    }
    if (device->pending_tap && !device->pressed && (now - device->tap_since) >= DOUBLE_TAP_MS) {
        pilot_tap(device);
    }
    if (device->menu_open && (now - device->menu_since) >= MENU_TIMEOUT_MS) {
        device->menu_open = false;
        change_interaction(device);
    }
    if (device->overlay_visible && (now - device->overlay_since) >= 1000U) {
        device->overlay_visible = false;
    }
    if ((device->mode == PILOT_ANALYZE || device->mode == PILOT_SEND) &&
        (now - device->stopped) >= PILOT_DELIVERY_MS) {
        pilot_abort_measurement(device, "Timeout");
    } else if ((device->mode == PILOT_RECEIPT || device->mode == PILOT_REJECT) &&
               (now - device->mode_since) >= 5000U && !device->menu_open) {
        enter(device, PILOT_LIVE, NULL);
    }
    bool exempt = (device->mode == PILOT_DEMO || device->mode == PILOT_REPLAY ||
                   device->mode == PILOT_RECORD || busy(device) ||
                   (device->inputs.external_power && device->exhibition));
    if (exempt) {
        device->last_action = now;
    } else if (!device->pressed && (now - device->last_action) >= PILOT_IDLE_TIMEOUT_MS) {
        shutdown(device);
    }
}

bool pilot_take_action(struct pilot_device *device, struct pilot_action *out)
{
    *out = device->action;
    device->action = (struct pilot_action){0};
    if (out->request == PILOT_REQUEST_SETUP) {
        device->request_inflight = true;
    }
    return out->request != PILOT_REQUEST_NONE;
}

void pilot_delivery_result(struct pilot_device *device, uint32_t identity, bool accepted)
{
    if (device->mode != PILOT_SEND || identity != device->identity) {
        return;
    }
    device->connected_session = false;
    if (accepted && (device->now - device->stopped) < PILOT_DELIVERY_MS) {
        enter(device, PILOT_RECEIPT, NULL);
    } else {
        enter(device, PILOT_REJECT, "Send failed");
    }
}

static unsigned signed_rate_to_tenths(float beats)
{
    return beats >= 30.0f && beats <= 200.0f ? (unsigned)(10.0f * beats + 0.5f) : 0U;
}

static bool microphone_mode(const struct pilot_device *device)
{
    return device->mode == PILOT_LIVE || device->mode == PILOT_MEASURE ||
           device->mode == PILOT_RECORD;
}

void pilot_collect_signals(struct pilot_device *device, struct audio_bpm_signals *pending)
{
    /* Detach the complete record while holding the same lock as the producer.
     * A cancelled worker must never take BEGIN from a newer session. */
    struct audio_bpm_signals *source = &device->signals;
    atomic_init(&pending->pendingSignals, atomic_exchange(&source->pendingSignals, 0U));
    atomic_init(&pending->beginSessionIdentity, atomic_load(&source->beginSessionIdentity));
    atomic_init(&pending->updateSequence, atomic_load(&source->updateSequence));
    atomic_init(&pending->updateCount, atomic_load(&source->updateCount));
    atomic_init(&pending->updateClippedSamples, atomic_load(&source->updateClippedSamples));
    atomic_init(&pending->updateSilentSamples, atomic_load(&source->updateSilentSamples));
    atomic_init(&pending->endSessionLengthSamples, atomic_load(&source->endSessionLengthSamples));
    atomic_init(&pending->endLastUpdateCount, atomic_load(&source->endLastUpdateCount));
}

void pilot_reports(struct pilot_device *device, const struct audio_bpm_reports *reports)
{
    if (reports->hasValidityUpdate && reports->validityUpdate.sessionIdentity == device->identity &&
        (microphone_mode(device) || device->mode == PILOT_ANALYZE)) {
        unsigned bpm = reports->validityUpdate.accepted && !device->interference.hold_seconds ?
            signed_rate_to_tenths(reports->validityUpdate.beatsPerMinute) : 0;
        device->display.bpm_tenths = bpm;
        device->display.confidence = bpm ? 100U : 0U;
        device->last_valid_sample = bpm ? device->sampled : 0U;
    }
    const struct audio_session_outcome *outcome = &reports->outcome;
    if (!reports->hasOutcome || device->mode != PILOT_ANALYZE ||
        !device->connected_session || outcome->sessionIdentity != device->identity) {
        return;
    }
    if (device->elapsed_at_stop < 15000U || outcome->sessionLengthSamples < AUDIO_MINIMUM_SESSION_SAMPLES) {
        pilot_abort_measurement(device, "Too short");
        return;
    }
    unsigned tenths = signed_rate_to_tenths(outcome->beatsPerMinute);
    if (!device->inputs.wireless) {
        pilot_abort_measurement(device, "No Wi-Fi");
        return;
    }
    if (device->inputs.external_power || device->warning || device->interference.hold_seconds ||
        !device->last_valid_sample ||
        (device->sampled - device->last_valid_sample) > CONFIDENCE_AGE_SAMPLES ||
        outcome->kind != AUDIO_SESSION_OUTCOME_VALID || !tenths ||
        outcome->sessionLengthSamples != device->sampled ||
        (device->now - device->stopped) >= PILOT_DELIVERY_MS) {
        pilot_abort_measurement(device, "Try again");
        return;
    }
    device->display.bpm_tenths = tenths;
    enter(device, PILOT_SEND, NULL);
    request(device, PILOT_REQUEST_DELIVER);
}

/* A modulated carrier can produce a strong envelope peak without distinct heart sounds.
 * At 40 Hz, the longest half-period in the analysis band is 12.5 ms. The lag search
 * includes either polarity, with one sample per millisecond of band-limited audio. */
static bool persistent_interference(struct pilot_device *device,
                                    const float analysis[PILOT_BLOCK_SAMPLES])
{
    _Static_assert(PILOT_SAMPLE_RATE == 16000U && PILOT_BLOCK_SAMPLES % 16U == 0U,
                   "Sample the 40-150 Hz branch at 1 kHz");
    struct pilot_interference *check = &device->interference;
    if (device->connected_session && check->hold_seconds) {
        return true;
    }
    for (unsigned index = 0; index < PILOT_BLOCK_SAMPLES; index += 16U) {
        const float current = analysis[index];
        const float power = current * current;
        unsigned position = check->cursor;
        for (unsigned lag = 0; lag < PILOT_LAG_COUNT; ++lag) {
            const float delayed = check->history[position];
            check->correlation[lag] += current * delayed;
            check->energy[lag] += power + delayed * delayed;
            if (++position == PILOT_LONGEST_LAG_MS) {
                position = 0;
            }
        }
        check->history[check->cursor] = current;
        if (++check->cursor == PILOT_LONGEST_LAG_MS) {
            check->cursor = 0;
        }
    }
    check->milliseconds += PILOT_BLOCK_SAMPLES / 16U;
    if (check->milliseconds == 1000U) {
        bool tonal = false;
        for (unsigned lag = 0; lag < PILOT_LAG_COUNT; ++lag) {
            float dot = check->correlation[lag];
            float magnitude = dot < 0.0f ? -dot : dot;
            if (check->energy[lag] > 0.0f && 2.0f * magnitude >= 0.70f * check->energy[lag]) {
                tonal = true;
            }
            check->energy[lag] = 0.0f;
            check->correlation[lag] = 0.0f;
        }
        check->milliseconds = 0;
        if (tonal && (check->previous_tonal || check->hold_seconds)) {
            /* The aggregate still contains the contaminated interval until a new
             * session. Local preview can recover after a window plus worker age. */
            check->hold_seconds = 8U + CONFIDENCE_AGE_SAMPLES / PILOT_SAMPLE_RATE;
        } else if (check->hold_seconds) {
            --check->hold_seconds;
        }
        check->previous_tonal = tonal;
    }
    return check->hold_seconds != 0U;
}

static void trace_block(struct pilot_device *device, const float analysis[PILOT_BLOCK_SAMPLES])
{
    _Static_assert(PILOT_BLOCK_SAMPLES == AUDIO_PROCESSING_CHUNK_SIZE, "Trace needs one filter chunk");
    const struct audio_listening_paths *paths = &device->paths;
    const float *selected = paths->selectedPath == AUDIO_LISTENING_PATH_BPM ? analysis :
                            paths->selectedPath == AUDIO_LISTENING_PATH_MURMUR ? paths->murmurSamples :
                            paths->rawSamples;
    for (unsigned index = 0; index < PILOT_BLOCK_SAMPLES; ++index) {
        float units = selected[index] / 256.0f;
        int32_t sample = units > 32767.0f ? 32767 : units < -32768.0f ? -32768 : (int32_t)units;
        if (sample * sample > device->trace_peak * device->trace_peak) {
            device->trace_peak = sample;
        }
    }
    if (++device->trace_count == 4U) {
        int8_t *wave = device->display.waveform;
        memmove(wave, wave + 1, sizeof(device->display.waveform) - 1U);
        /* Scale the picture independently of the headset gain and the estimator. */
        int magnitude = device->trace_peak < 0 ? -device->trace_peak : device->trace_peak;
        device->trace_range -= (device->trace_range - 128) / 80;
        if (magnitude > device->trace_range) {
            device->trace_range = magnitude;
        }
        int height = device->trace_peak * 112 / device->trace_range;
        wave[sizeof(device->display.waveform) - 1U] = (int8_t)height;
        device->trace_count = 0;
        device->trace_peak = 0;
    }
}

static int16_t replay_sample(const struct pilot_device *device, unsigned sample)
{
    unsigned length = device->recording_samples;
    unsigned distance = length - sample - 1U;
    if (distance > sample) {
        distance = sample;
    }
    int32_t value = device->recording[sample];
    return (int16_t)(distance < 80U ? value * (int32_t)distance / 80 : value);
}

bool pilot_clip_selected(const struct pilot_device *device)
{
    return device->mode == PILOT_DEMO || device->mode == PILOT_REPLAY;
}

bool pilot_audio_block(struct pilot_device *device, const int32_t microphone[PILOT_BLOCK_SAMPLES],
                       int32_t output[PILOT_BLOCK_SAMPLES])
{
    int32_t source[PILOT_BLOCK_SAMPLES];
    float analysis[PILOT_BLOCK_SAMPLES];
    bool wake = false;
    bool microphone_active = microphone_mode(device) && !device->inputs.external_power;
    bool playback = pilot_clip_selected(device);
    if ((!microphone_active && !playback) || device->warning) {
        memset(output, 0, sizeof(source));
        return false;
    }
    if (device->needs_reset) {
        audio_beginListeningPaths(&device->paths, (enum audio_listening_path)device->display.filter);
        device->needs_reset = false;
    }
    if (microphone_active && !device->session_open) {
        /* A cancelled session can still have an unconsumed END signal. */
        atomic_store_explicit(&device->signals.pendingSignals, 0U, memory_order_release);
        audio_beginBpmSession(&device->session, &device->store, &device->signals, device->identity);
        device->session_open = true;
        wake = true;
    }
    for (unsigned index = 0; index < PILOT_BLOCK_SAMPLES; ++index) {
        if (playback) {
            int16_t value = device->mode == PILOT_DEMO ?
                device->clips[device->display.demo][device->playhead] :
                replay_sample(device, device->playhead);
            source[index] = (int32_t)value * 65536;
            unsigned length = device->mode == PILOT_DEMO ? PILOT_CLIP_SAMPLES : device->recording_samples;
            if (++device->playhead >= length) {
                device->playhead = 0;
            }
        } else {
            source[index] = microphone[index];
            if (device->mode == PILOT_RECORD && device->recording_samples < PILOT_CLIP_SAMPLES) {
                device->recording[device->recording_samples++] = (int16_t)(source[index] / 65536);
            }
        }
    }
    /* Leave analog gain qualification to the actual headset and dummy-load test. */
    unsigned gain = device->inputs.headphones && !device->inputs.usb_inhibited ?
                    device->display.volume * 80U / 100U : 0;
    audio_processListeningBlock(&device->paths, source, analysis, output, PILOT_BLOCK_SAMPLES,
                                (enum audio_listening_path)device->display.filter, gain);
    if (!gain) {
        memset(output, 0, sizeof(source));
        reset_output(device);
    } else if (device->fade_position < PILOT_FADE_SAMPLES) {
        for (unsigned index = 0; index < PILOT_BLOCK_SAMPLES &&
                                 device->fade_position < PILOT_FADE_SAMPLES; ++index) {
            int32_t units = output[index] / 256;
            float fraction = (float)++device->fade_position / (float)PILOT_FADE_SAMPLES;
            output[index] = (int32_t)((float)units * fraction) * 256;
        }
    }
    trace_block(device, analysis);
    if (microphone_active) {
        if (persistent_interference(device, analysis)) {
            clear_estimate(device);
        }
        struct bpm_clipping_and_silence_counts counts = {0};
        audio_countClippedAndSilentSamples(source, PILOT_BLOCK_SAMPLES, &counts);
        if (audio_addBpmSessionBlock(&device->session, &device->store, &device->signals,
                                     analysis, &counts, PILOT_BLOCK_SAMPLES)) {
            wake = true;
        }
        device->sampled = device->session.lengthSamples;
        if (device->last_valid_sample && device->sampled - device->last_valid_sample > CONFIDENCE_AGE_SAMPLES) {
            clear_estimate(device);
        }
    }
    if (device->mode == PILOT_RECORD && device->recording_samples == PILOT_CLIP_SAMPLES) {
        enter(device, PILOT_REPLAY, NULL);
    }
    return wake;
}

bool pilot_recording_active(const struct pilot_device *device)
{
    return device->mode == PILOT_RECORD && device->recording_samples != 0;
}

void pilot_screen_snapshot(const struct pilot_device *device, struct pilot_display *screen)
{
    *screen = device->display;
    screen->milliseconds = device->now;
    screen->elapsed = device->now - device->mode_since;
    screen->battery = device->inputs.battery;
    screen->wifi = device->inputs.wireless;
    screen->charging = device->inputs.charging;
    screen->connected = device->mode == PILOT_ARMED || device->mode == PILOT_RECEIPT ||
                        device->connected_session;
    screen->notice = device->reason;
    switch (device->mode) {
    case PILOT_LIVE:
        screen->screen = SCREEN_LIVE;
        if (device->inputs.external_power) {
            screen->screen = SCREEN_ERROR;
            screen->notice = "Remove USB";
        }
        break;
    case PILOT_RECORD:
        if (!pilot_recording_active(device)) {
            screen->screen = SCREEN_LIVE;
            screen->notice = "Preparing clip";
            break;
        }
        screen->screen = SCREEN_RECORD;
        screen->progress = device->recording_samples * 100U / PILOT_CLIP_SAMPLES;
        screen->elapsed = device->recording_samples / 16U;
        break;
    case PILOT_REPLAY:
        screen->screen = SCREEN_REPLAY;
        screen->progress = device->recording_samples ? device->playhead * 100U / device->recording_samples : 0;
        break;
    case PILOT_DEMO:
        screen->screen = SCREEN_DEMO;
        screen->progress = device->playhead * 100U / PILOT_CLIP_SAMPLES;
        break;
    case PILOT_ARMED:
        screen->screen = SCREEN_CONNECTED;
        break;
    case PILOT_MEASURE:
    case PILOT_ANALYZE:
        if (device->sampled < AUDIO_MINIMUM_SESSION_SAMPLES || !screen->bpm_tenths) {
            screen->screen = SCREEN_ACQUIRING;
            screen->bpm_tenths = 0;
            screen->confidence = 0;
        } else {
            screen->screen = SCREEN_LIVE;
        }
        break;
    case PILOT_SEND:
        screen->screen = SCREEN_SENDING;
        screen->notice = "Tap to cancel";
        break;
    case PILOT_RECEIPT:
        screen->screen = SCREEN_RECEIVED;
        break;
    case PILOT_PREFERENCES:
        screen->screen = SCREEN_SETTINGS;
        screen->notice = device->preference == 0 ? "Rotate 180" : device->preference == 1 ?
                        (device->exhibition ? "Exhibit off" : "Exhibit on") :
                        device->preference == 2 ? "Reset visit" : "Back";
        break;
    case PILOT_SETUP:
        screen->screen = SCREEN_WIFI_SETUP;
        break;
    case PILOT_POWER_DOWN:
        screen->screen = SCREEN_OFF;
        return;
    case PILOT_FAULT:
        screen->screen = SCREEN_ERROR;
        return;
    case PILOT_REJECT:
        screen->screen = SCREEN_ERROR;
        break;
    }
    if (device->menu_open) {
        screen->screen = SCREEN_MENU;
    } else if (device->overlay_visible && device->mode != PILOT_SEND && device->mode != PILOT_ANALYZE &&
               device->mode != PILOT_REJECT && device->mode != PILOT_RECEIPT &&
               device->mode != PILOT_SETUP && device->mode != PILOT_ARMED) {
        screen->screen = device->overlay;
    }
    if (device->mode == PILOT_DEMO) {
        screen->notice = "DEMO";
    }
    uint32_t held = device->now - device->press_since;
    if (device->pressed && held >= 400U) {
        screen->screen = SCREEN_HOLD;
        screen->progress = held >= OFF_HOLD_MS ? 100 : held * 100U / OFF_HOLD_MS;
        screen->elapsed = held;
        screen->notice = held >= WIFI_HOLD_MS && device->pressed_interaction == device->interaction &&
                         device->mode == PILOT_LIVE && !device->menu_open ?
                         "Wi-Fi setup" : "Power off";
    }
    if (device->warning) {
        screen->screen = SCREEN_ERROR;
        screen->notice = "Battery low";
        screen->bpm_tenths = 0;
    }
}
