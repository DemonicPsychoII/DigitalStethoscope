#include "controls.h"
#include "schedule.h"
#include "monitor.h"
#include <stdlib.h>
#include <stdio.h>
#undef assert
#define assert(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
        exit(1); \
    } \
} while (0)
#include <limits.h>
#include <string.h>

static int16_t recording[PILOT_CLIP_SAMPLES];
static int16_t clip[PILOT_CLIP_SAMPLES];
static const int16_t *const clips[] = {clip, clip, clip};
static struct pilot_device device;
static struct pilot_controls controls;
static struct board_sample sample;
static struct pilot_schedule schedule;
static uint32_t now;
static const uint8_t defaults[] = {1, 0, 0};

static void reset(void)
{
    now = UINT32_MAX - 100U;
    memset(&controls, 0, sizeof(controls));
    sample = (struct board_sample){.battery_percent = 80};
    schedule = (struct pilot_schedule){0};
    pilot_init(&device, recording, clips, now);
    pilot_restore(&device, &controls, defaults);
}

static void step(uint32_t interval)
{
    now += interval;
    (void)pilot_apply_inputs(&device, &controls, &sample, true, now);
    sample.detents = 0;
}

static void arm(void)
{
    pilot_double_tap(&device);
    pilot_turn(&device, 3);
    pilot_tap(&device);
    assert(device.mode == PILOT_ARMED);
}

static void test_wake(void)
{
    struct power_key key = {0};
    assert(pilot_power_key_sample(&key, false, 2500) == POWER_KEY_CANCEL);
    for (unsigned index = 0; index < 2; ++index) {
        key = (struct power_key){0};
        uint32_t start = UINT32_MAX - 750U;
        assert(pilot_power_key_sample(&key, true, start) == POWER_KEY_WAIT);
        assert(key.progress == 0);
        assert(pilot_power_key_sample(&key, true, start + 1000U) == POWER_KEY_WAIT);
        assert(key.progress == 50);
        assert(pilot_power_key_sample(&key, false, start + 1234U) == POWER_KEY_WAIT);
        assert(pilot_power_key_sample(&key, true, start + 1244U) == POWER_KEY_WAIT);
        uint32_t end = start + 1999 + index;
        enum power_key_result pending = index ? POWER_KEY_READY : POWER_KEY_WAIT;
        assert(pilot_power_key_sample(&key, false, end) == pending);
        assert(pilot_power_key_sample(&key, false, end + 29) == pending);
        assert(pilot_power_key_sample(&key, false, end + 30) ==
               (index ? POWER_KEY_ACCEPT : POWER_KEY_CANCEL));
    }
    key = (struct power_key){0};
    assert(pilot_power_key_sample(&key, true, 25000U) == POWER_KEY_WAIT);
    assert(pilot_power_key_sample(&key, true, 27000U) == POWER_KEY_READY);
    assert(pilot_power_key_sample(&key, true, 32000U) == POWER_KEY_CANCEL);
}

static void test_preferences(void)
{
    reset();
    const uint8_t invalid[] = {1, 1, 255};
    pilot_restore(&device, &controls, invalid);
    assert(!device.display.rotated && controls.resume_volume == 0);
    const uint8_t saved[] = {1, 1, 83};
    pilot_restore(&device, &controls, saved);
    assert(device.display.rotated && !device.display.volume);
    assert(!pilot_output_enabled(&device, &controls));
    step(0);
    sample.jack = true;
    step(5);
    sample.detents = 1;
    step(99);
    assert(!device.inputs.headphones && !controls.enabled && !device.display.volume);
    sample.detents = 1;
    step(1);
    assert(device.inputs.headphones && !controls.enabled && !device.display.volume);
    sample.detents = 1;
    step(2);
    assert(device.display.volume == 20 && controls.enabled && pilot_output_enabled(&device, &controls));
    sample.detents = 1;
    step(2);
    assert(device.display.volume == 23);
    pilot_double_tap(&device);
    sample.detents = 1;
    step(3);
    assert(device.display.menu == 1 && device.display.volume == 23);
    pilot_double_tap(&device);
    sample.jack = false;
    step(1);
    assert(!pilot_output_enabled(&device, &controls) && !device.display.volume);
    uint8_t restored[3];
    pilot_preferences(&device, &controls, restored);
    assert(restored[0] == 1 && restored[1] == 1 && restored[2] == 23);
    sample.jack = true;
    step(1);
    step(100);
    assert(!pilot_output_enabled(&device, &controls));
    sample.detents = 1;
    step(5);
    assert(pilot_output_enabled(&device, &controls) && device.display.volume == 3);
    sample.external_power = true;
    step(1);
    assert(!pilot_output_enabled(&device, &controls));
    pilot_double_tap(&device);
    pilot_turn(&device, 2);
    pilot_tap(&device);
    assert(device.mode == PILOT_DEMO && !pilot_output_enabled(&device, &controls));
    assert(device.inputs.usb_inhibited);
    assert(pilot_next_operation(&device, &schedule, true, false) == OPERATION_STOP_AUDIO);
    sample.detents = 1;
    step(99);
    assert(!device.display.volume);
    step(1);
    assert(!device.inputs.usb_inhibited && !pilot_output_enabled(&device, &controls));
    assert(pilot_next_operation(&device, &schedule, false, false) == OPERATION_START_AUDIO);
    sample.detents = 1;
    step(1);
    assert(pilot_output_enabled(&device, &controls));
    sample.charge_fault = true;
    step(1);
    assert(!pilot_output_enabled(&device, &controls) && device.inputs.usb_inhibited);
    sample.charge_fault = false;
    step(20);
    step(99);
    assert(device.inputs.usb_inhibited && device.mode == PILOT_DEMO);
    step(1);
    assert(!device.inputs.usb_inhibited && !pilot_output_enabled(&device, &controls));
    sample.detents = 1;
    step(1);
    assert(pilot_output_enabled(&device, &controls));
    sample.charging = true;
    step(1);
    assert(!pilot_output_enabled(&device, &controls) && device.inputs.usb_inhibited);
    step(99);
    assert(device.mode == PILOT_DEMO);
    step(1);
    assert(device.mode == PILOT_FAULT && !pilot_output_enabled(&device, &controls));
}

static void test_contacts(void)
{
    reset();
    sample.selected_filter = 2;
    step(0);
    step(29);
    assert(device.display.filter == 0);
    step(1);
    assert(device.display.filter == 2);
    sample.selected_filter = -1;
    step(2);
    step(999);
    assert(device.display.filter == 2 && device.mode == PILOT_LIVE);
    sample.selected_filter = 1;
    step(2);
    step(30);
    assert(device.display.filter == 1 && device.mode == PILOT_LIVE);
    sample.selected_filter = 3;
    step(3);
    step(1000);
    assert(device.mode == PILOT_FAULT && strcmp(device.reason, "Check slider") == 0);
    reset();
    step(0);
    sample.key = true;
    step(1);
    sample.key = false;
    step(28);
    step(100);
    assert(!device.pending_tap && !device.pressed);
    sample.key = true;
    step(10);
    step(30);
    assert(device.pressed);
    step(2000);
    assert(device.mode == PILOT_LIVE);
    sample.key = false;
    step(1);
    step(30);
    assert(device.mode == PILOT_SETUP);
    reset();
    sample.charge_fault = true;
    step(0);
    step(99);
    assert(device.mode == PILOT_LIVE);
    step(1);
    assert(device.mode == PILOT_FAULT && !device.display.volume);
}

static void test_detents(void)
{
    const unsigned clockwise[] = {0, 1, 3, 2, 0};
    const unsigned counterclockwise[] = {0, 2, 3, 1, 0};
    const unsigned bounce[] = {0, 1, 0, 1, 3, 2, 3, 2, 0};
    const unsigned skip[] = {0, 3, 1, 2, 0};
    struct trace {
        const unsigned *steps;
        unsigned length;
        int expected;
    };
    const struct trace traces[] = {
        {clockwise, 5, 1}, {counterclockwise, 5, -1}, {bounce, 9, 1}, {skip, 5, 0}
    };
    for (unsigned trace = 0; trace < 4; ++trace) {
        struct pilot_encoder encoder = {0};
        for (unsigned step_index = 0; step_index < traces[trace].length; ++step_index) {
            unsigned phase = traces[trace].steps[step_index];
            int result = pilot_encoder_sample(&encoder, phase & 2U, phase & 1U);
            assert(result == (step_index + 1U == traces[trace].length ? traces[trace].expected : 0));
        }
    }
    reset();
    pilot_double_tap(&device);
    pilot_turn(&device, -1);
    assert(device.display.menu == 4);
    pilot_turn(&device, 1);
    assert(device.display.menu == 0);
    pilot_turn(&device, INT_MIN);
    pilot_turn(&device, INT_MAX);
    assert(device.display.menu == 4);
    pilot_tick(&device, now + 5000U);
    assert(!device.menu_open);
    pilot_turn(&device, INT_MAX);
    assert(device.display.volume == 100U);
    pilot_turn(&device, INT_MIN);
    assert(device.display.volume == 0U);
}

static void microphone_block(unsigned period, unsigned block, int32_t output[PILOT_BLOCK_SAMPLES])
{
    int32_t input[PILOT_BLOCK_SAMPLES];
    for (unsigned index = 0; index < PILOT_BLOCK_SAMPLES; ++index) {
        unsigned sample_index = block * PILOT_BLOCK_SAMPLES + index;
        unsigned limit = (sample_index % 1024U) < 70U ? 28000U : 1000U;
        int32_t amplitude = (int32_t)limit * 65536;
        input[index] = (sample_index % period < period/2U) ? amplitude : -amplitude;
    }
    (void)pilot_audio_block(&device, input, output);
    pilot_tick(&device, now += 4U);
}

static void test_erasure(void)
{
    reset();
    device.incremental_erasure = true;
    int32_t output[64];
    pilot_tap(&device);
    for (unsigned index = 0; index < 2500; ++index) {
        microphone_block(8, index, output);
    }
    assert(device.mode == PILOT_REPLAY && device.recording_samples == PILOT_CLIP_SAMPLES);
    for (unsigned index = 0; index < BPM_STORE_SIZE; ++index) {
        assert(atomic_load(&device.store.values[index]) == 0);
    }
    pilot_tap(&device);
    assert(device.mode == PILOT_LIVE && device.recording_samples);
    pilot_tick(&device, now += 29999U);
    assert(device.recording_samples == PILOT_CLIP_SAMPLES);
    pilot_tick(&device, ++now);
    assert(!device.recording_samples && device.erase_until == PILOT_CLIP_SAMPLES);
    pilot_erase_step(&device, 512U);
    assert(recording[0] && recording[PILOT_CLIP_SAMPLES - 513U]);
    assert(!recording[PILOT_CLIP_SAMPLES - 512U] && !recording[PILOT_CLIP_SAMPLES - 1U]);
    pilot_tap(&device);
    microphone_block(16, 0, output);
    int16_t replacement[64];
    memcpy(replacement, recording, sizeof(replacement));
    for (unsigned index = 0; index < 313; ++index) {
        pilot_erase_step(&device, 512U);
    }
    assert(!device.erase_until && device.recording_samples == 64U);
    assert(!memcmp(replacement, recording, sizeof(replacement)));
    for (unsigned index = 64; index < PILOT_CLIP_SAMPLES; ++index) {
        assert(recording[index] == 0);
    }
    pilot_tap(&device);
    assert(device.mode == PILOT_REPLAY);
    pilot_visitor_reset(&device);
    assert(device.mode == PILOT_LIVE && device.recording_samples == 0);
    pilot_double_tap(&device);
    pilot_turn(&device, 1);
    pilot_tap(&device);
    assert(device.mode == PILOT_REJECT);
    pilot_erase_step(&device, PILOT_CLIP_SAMPLES);
    for (unsigned index = 0; index < PILOT_CLIP_SAMPLES; ++index) {
        assert(!recording[index]);
    }
}

static void test_worker_deadline(void)
{
    struct pilot_monitor monitor = {0};
    uint32_t start = UINT32_MAX - 100U;
    assert(!pilot_worker_stalled(&monitor, start));
    pilot_notify_worker(&monitor, start, 190U);
    pilot_notify_worker(&monitor, start + 300U, 890U);
    assert(!pilot_worker_stalled(&monitor, start + 1999U));
    assert(pilot_worker_stalled(&monitor, start + 2000U));
    assert(pilot_claim_worker(&monitor) == 190U);
    assert(pilot_worker_stalled(&monitor, start + 2000U));
    pilot_notify_worker(&monitor, start + 2200U, 4012U);
    assert(pilot_worker_stalled(&monitor, start + 2200U));
    pilot_complete_worker(&monitor);
    assert(!pilot_worker_stalled(&monitor, start + 4199U));
    assert(pilot_worker_stalled(&monitor, start + 4200U));
    assert(pilot_claim_worker(&monitor) == 4012U);
    pilot_complete_worker(&monitor);
    assert(!pilot_worker_stalled(&monitor, start + 9000U));
    pilot_notify_worker(&monitor, 0, 0);
    assert(!pilot_worker_stalled(&monitor, 0));
    assert(pilot_worker_stalled(&monitor, 1999U));
}

static void test_cancelled_worker(void)
{
    reset();
    step(1);
    int32_t output[64];
    microphone_block(8, 0, output);
    uint32_t cancelled = device.identity;
    struct audio_bpm_signals pending;
    pilot_collect_signals(&device, &pending);
    assert(!atomic_load(&device.signals.pendingSignals));
    pilot_visitor_reset(&device);
    microphone_block(8, 1, output);
    assert(cancelled != device.identity);
    struct audio_bpm_worker worker;
    struct audio_bpm_reports reports;
    audio_initializeBpmWorker(&worker);
    audio_runBpmWorkerStep(&worker, &device.store, &pending, &reports);
    assert(worker.sessionIdentity == cancelled);
    assert(atomic_load(&device.signals.pendingSignals));
    pilot_collect_signals(&device, &pending);
    audio_runBpmWorkerStep(&worker, &device.store, &pending, &reports);
    assert(worker.sessionIdentity == device.identity && !reports.hasOutcome);
    assert(!atomic_load(&device.signals.pendingSignals));
    assert(audio_endBpmSession(&device.session, &device.signals));
    pilot_collect_signals(&device, &pending);
    pilot_visitor_reset(&device);
    microphone_block(8, 2, output);
    audio_runBpmWorkerStep(&worker, &device.store, &pending, &reports);
    assert(reports.hasOutcome && reports.outcome.kind == AUDIO_SESSION_OUTCOME_CANCELLED);
    assert(reports.outcome.sessionIdentity != device.identity);
    assert(atomic_load(&device.signals.pendingSignals));
    pilot_reports(&device, &reports);
    assert(device.mode == PILOT_LIVE && !device.display.bpm_tenths);
}

static void test_trace(void)
{
    int8_t traces[3][120];
    for (unsigned filter = 0; filter < 3; ++filter) {
        for (unsigned volume = 0; volume <= 100; volume += 50) {
            reset();
            device.inputs.headphones = true;
            device.display.volume = volume;
            pilot_filter(&device, filter);
            int32_t output[64];
            bool sound = false;
            for (unsigned block = 0; block < 500; ++block) {
                microphone_block(24U, block, output);
                for (unsigned sample_index = 0; sample_index < 64; ++sample_index) {
                    int32_t sample_value = output[sample_index];
                    sound |= sample_value != 0;
                    assert(sample_value >= -7130316 * 256 && sample_value <= 7130316 * 256);
                    if (block < 62U) {
                        int32_t fade_limit = (int32_t)((int64_t)7130316 *
                            (block * 64U + sample_index + 1U) / 4000U + 1) * 256;
                        assert(sample_value >= -fade_limit && sample_value <= fade_limit);
                    }
                }
            }
            assert(sound == (volume != 0));
            if (!volume) {
                memcpy(traces[filter], device.display.waveform, 120);
            }
            assert(memcmp(traces[filter], device.display.waveform, 120) == 0);
        }
    }
    assert(memcmp(traces[0], traces[1], 120) && memcmp(traces[1], traces[2], 120));
}

static void test_power_loss(void)
{
    reset();
    step(30);
    pilot_tap(&device);
    int32_t output[64];
    microphone_block(8, 0, output);
    assert(device.recording_samples == 64U);
    sample.battery_warning = true;
    step(1);
    assert(device.warning && !device.recording_samples && !pilot_output_enabled(&device, &controls));
    step(4999);
    assert(device.mode != PILOT_POWER_DOWN);
    step(1);
    assert(device.mode == PILOT_POWER_DOWN);
    reset();
    step(1);
    pilot_tap(&device);
    microphone_block(8, 0, output);
    pilot_tap(&device);
    sample.external_power = true;
    step(1);
    assert(device.mode == PILOT_REJECT && !device.recording_samples);
    pilot_tap(&device);
    pilot_double_tap(&device);
    pilot_turn(&device, 4);
    pilot_tap(&device);
    pilot_turn(&device, 1);
    pilot_tap(&device);
    assert(device.exhibition);
    step(600001U);
    assert(device.mode == PILOT_LIVE && device.exhibition);
    sample.external_power = false;
    step(1);
    assert(!device.exhibition);
}

static enum pilot_operation act(bool audio, bool quiet)
{
    return pilot_next_operation(&device, &schedule, audio, quiet);
}

static void test_radio(void)
{
    reset();
    step(0);
    assert(act(false, false) == OPERATION_START_AUDIO);
    assert(act(true, false) == OPERATION_NONE && schedule.radio == RADIO_UNUSED);
    pilot_button(&device, true);
    pilot_tick(&device, now += 2001U);
    pilot_button(&device, false);
    assert(act(true, false) == OPERATION_STOP_AUDIO);
    assert(schedule.setup_requested && schedule.radio == RADIO_UNUSED);
    assert(act(false, false) == OPERATION_RESUME_RADIO);
    assert(act(false, false) == OPERATION_SETUP && !schedule.setup_requested);
    assert(act(false, false) == OPERATION_NONE);
    pilot_tap(&device);
    assert(act(false, false) == OPERATION_PAUSE_RADIO);
    assert(act(false, false) == OPERATION_NONE);
    assert(act(false, true) == OPERATION_START_AUDIO);
    assert(schedule.radio == RADIO_PAUSED);
    arm();
    assert(act(true, false) == OPERATION_STOP_AUDIO);
    assert(act(false, false) == OPERATION_RESUME_RADIO);
    device.server_unavailable = true;
    pilot_tap(&device);
    assert(device.mode == PILOT_REJECT && act(false, false) == OPERATION_PAUSE_RADIO);
    pilot_tap(&device);
    pilot_tick(&device, now += 1499);
    assert(act(false, false) == OPERATION_NONE && device.mode == PILOT_LIVE);
    pilot_tick(&device, ++now);
    assert(act(false, false) == OPERATION_NONE && device.mode == PILOT_FAULT);
}

static void inject_valid_report(bool interference)
{
    reset();
    step(1);
    arm();
    assert(act(false, false) == OPERATION_RESUME_RADIO);
    pilot_tap(&device);
    assert(act(false, false) == OPERATION_PAUSE_RADIO);
    assert(act(false, false) == OPERATION_NONE);
    assert(act(false, true) == OPERATION_START_AUDIO);
    assert(device.mode == PILOT_MEASURE && schedule.radio == RADIO_PAUSED);
    int32_t output[64];
    for (unsigned block = 0; block < 3750; ++block) {
        if (interference) {
            microphone_block(160, block, output);
        } else {
            int32_t input[PILOT_BLOCK_SAMPLES];
            for (unsigned index = 0; index < PILOT_BLOCK_SAMPLES; ++index) {
                unsigned position = block * PILOT_BLOCK_SAMPLES + index;
                /* 16,000 samples/s times 60 divided by 13,107 gives 73.24 beats/min. */
                int32_t amplitude = (position % 13107U < 1200U) ? 4096 : 32;
                input[index] = (position % 160U < 80U ? amplitude : -amplitude) * 65536;
            }
            (void)pilot_audio_block(&device, input, output);
            pilot_tick(&device, now += 4U);
        }
    }
    pilot_tap(&device);
    assert(device.mode == PILOT_ANALYZE);
    struct audio_bpm_reports reports = {
        .hasValidityUpdate = true,
        .validityUpdate = {.sessionIdentity = device.identity, .accepted = true, .beatsPerMinute = 73.24f},
        .hasOutcome = true,
        .outcome = {.sessionIdentity = device.identity, .kind = AUDIO_SESSION_OUTCOME_VALID,
                    .beatsPerMinute = 73.24f, .sessionLengthSamples = 240000U, .coveredSamples = 240000U}
    };
    pilot_reports(&device, &reports);
}

static void start_send(void)
{
    inject_valid_report(false);
    assert(device.mode == PILOT_SEND && device.display.bpm_tenths == 732);
    assert(act(true, false) == OPERATION_STOP_AUDIO);
    assert(act(true, false) == OPERATION_STOP_AUDIO);
}

static void test_submit(void)
{
    inject_valid_report(true);
    assert(device.mode == PILOT_REJECT && !device.display.bpm_tenths);
    assert(act(false, true) != OPERATION_SUBMIT && !schedule.delivery.bpm_tenths);
    start_send();
    assert(act(false, true) == OPERATION_SUBMIT);
    assert(schedule.delivery.bpm_tenths == 732 && schedule.submitted_id == device.identity);
    schedule.radio = RADIO_ACTIVE;
    assert(act(false, false) == OPERATION_NONE);
    pilot_delivery_result(&device, schedule.submitted_id ^ 1U, true);
    assert(device.mode == PILOT_SEND);
    pilot_delivery_result(&device, schedule.submitted_id, true);
    assert(device.mode == PILOT_RECEIPT);
    assert(act(false, false) == OPERATION_PAUSE_RADIO);
    assert(schedule.submitted_id == 0 && !schedule.delivery.bpm_tenths);
    start_send();
    pilot_tick(&device, now + 10000U);
    assert(device.mode == PILOT_REJECT && act(false, true) != OPERATION_SUBMIT);
    start_send();
    sample.external_power = true;
    step(1);
    assert(device.mode == PILOT_REJECT && act(false, true) != OPERATION_SUBMIT);
    start_send();
    device.inputs.wireless = false;
    assert(act(false, true) != OPERATION_SUBMIT && device.mode == PILOT_REJECT);
    start_send();
    pilot_visitor_reset(&device);
    assert(!device.display.bpm_tenths && act(false, true) != OPERATION_SUBMIT);
}

static void press_key(uint32_t delay, uint32_t held)
{
    sample.key = true;
    step(delay);
    step(30);
    sample.key = false;
    step(held);
    step(30);
    step(330);
}

static void test_gesture_context(void)
{
    for (unsigned armed = 0; armed < 2; ++armed) {
        for (unsigned offset = 4930; offset < 5000; offset += 10) {
            reset();
            step(1);
            if (armed) {
                arm();
            }
            pilot_double_tap(&device);
            pilot_turn(&device, 2);
            press_key(offset, 100);
            assert(!device.menu_open);
            assert(device.mode == (armed ? PILOT_ARMED : PILOT_LIVE));
            assert(!device.recording_samples && !device.connected_session);
        }
    }
    start_send();
    pilot_delivery_result(&device, device.identity, true);
    assert(device.mode == PILOT_RECEIPT);
    press_key(4975, 65);
    assert(device.mode == PILOT_LIVE && !device.recording_samples);

    reset();
    step(1);
    pilot_double_tap(&device);
    pilot_turn(&device, 4);
    pilot_tap(&device);
    pilot_turn(&device, 2);
    pilot_button(&device, true);
    pilot_tick(&device, now += 64);
    pilot_button(&device, false);
    pilot_turn(&device, 1);
    step(350);
    assert(device.mode == PILOT_PREFERENCES && device.preference == 3 && !device.visit_resets);
    pilot_turn(&device, -1);
    pilot_double_tap(&device);
    press_key(1, 60);
    assert(device.mode == PILOT_LIVE && !device.visit_resets);
    pilot_double_tap(&device);
    pilot_turn(&device, 4);
    pilot_tap(&device);
    pilot_turn(&device, 2);
    press_key(1, 60);
    assert(device.mode == PILOT_LIVE && device.visit_resets == 1 && !device.display.volume);
    assert(!controls.enabled && !controls.last_volume);

    reset();
    step(1);
    pilot_button(&device, true);
    pilot_tick(&device, now += 60);
    pilot_cancel_button(&device);
    pilot_button(&device, false);
    step(320);
    assert(!device.pressed && !device.pending_tap && device.mode == PILOT_LIVE);
    pilot_double_tap(&device);
    pilot_button(&device, true);
    pilot_tick(&device, now += 5000);
    assert(device.mode == PILOT_POWER_DOWN);
}

static void test_abort_submission(void)
{
    for (int operation = 0; operation < 3; ++operation) {
        start_send();
        assert(act(false, true) == OPERATION_SUBMIT);
        schedule.radio = RADIO_ACTIVE;
        uint32_t identity = device.identity;
        if (operation == 0) {
            pilot_button(&device, true);
            pilot_tick(&device, now += 60);
            pilot_button(&device, false);
        } else if (operation == 1) {
            struct pilot_inputs offline = device.inputs;
            offline.wireless = false;
            pilot_update_inputs(&device, offline);
        } else {
            press_key(10, 60);
        }
        assert(device.mode == PILOT_REJECT && device.identity != identity);
        assert(!strcmp(device.reason, "Unconfirmed"));
        assert(act(false, false) == OPERATION_PAUSE_RADIO);
        assert(!schedule.submitted_id && !schedule.delivery.bpm_tenths);
        pilot_delivery_result(&device, identity, true);
        assert(device.mode == PILOT_REJECT && !device.display.bpm_tenths);
    }
    start_send();
    pilot_button(&device, true);
    pilot_tick(&device, now += 60);
    pilot_cancel_button(&device);
    pilot_button(&device, false);
    assert(device.mode == PILOT_SEND);
    pilot_delivery_result(&device, device.identity, true);
    assert(device.mode == PILOT_RECEIPT);
}

static void test_output_interlocks(void)
{
    int32_t output[64];
    struct pilot_display screen;
    reset();
    step(1);
    pilot_tap(&device);
    pilot_screen_snapshot(&device, &screen);
    assert(!pilot_recording_active(&device) && screen.screen == SCREEN_LIVE);
    assert(strcmp(screen.notice, "Preparing clip") == 0);
    pilot_tap(&device);
    assert(device.mode == PILOT_LIVE && !device.recording_samples);
    pilot_tap(&device);
    microphone_block(8, 0, output);
    pilot_screen_snapshot(&device, &screen);
    assert(pilot_recording_active(&device) && screen.screen == SCREEN_RECORD && screen.elapsed == 4);

    reset();
    sample.jack = true;
    step(1);
    step(100);
    sample.key = true;
    step(1);
    step(30);
    sample.jack = false;
    step(2700);
    assert(device.pressed && device.mode == PILOT_LIVE);
    step(2299);
    assert(device.mode == PILOT_LIVE);
    step(1);
    assert(device.mode == PILOT_POWER_DOWN);

    reset();
    sample.jack = true;
    step(1);
    step(100);
    for (unsigned index = 0; index < PILOT_CLIP_SAMPLES; ++index) {
        clip[index] = (index & 1U) ? 16000 : -16000;
    }
    pilot_double_tap(&device);
    pilot_turn(&device, 2);
    pilot_tap(&device);
    sample.detents = 34;
    step(5);
    assert(device.mode == PILOT_DEMO && pilot_output_enabled(&device, &controls));
    for (unsigned block = 0; block < 70; ++block) {
        microphone_block(8, block, output);
    }
    assert(device.fade_position == PILOT_FADE_SAMPLES && output[63] == 16000 * 65536);
    assert(device.paths.limiterDelayPeak > 0.0f);
    sample.external_power = true;
    step(1);
    assert(!pilot_output_enabled(&device, &controls) && !device.fade_position);
    assert(!device.paths.limiterDelayPeak && !device.paths.hasAppliedListeningGain);
    step(100);
    sample.detents = 1;
    step(2);
    assert(device.display.volume == 3 && pilot_output_enabled(&device, &controls));
    microphone_block(8, 71, output);
    for (unsigned index = 0; index < 64; ++index) {
        assert(output[index] == 0);
    }
    microphone_block(8, 72, output);
    for (unsigned index = 0; index < 64; ++index) {
        assert(abs(output[index]) <= 14 * 65536);
    }
    assert(device.fade_position == 128);
}

static unsigned randomized(void)
{
    static uint32_t random_state = 0xB1170001U;
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}

static void test_event_sequences(void)
{
    reset();
    device.incremental_erasure = true;
    bool audio = false;
    int32_t output[64];
    for (unsigned index = 0; index < 120000U; ++index) {
        uint32_t value = randomized();
        switch (value % 20U) {
        case 0: pilot_double_tap(&device); break;
        case 1: sample.detents = (int)(value % 7U) - 3; break;
        case 2: sample.key = !sample.key; break;
        case 3: sample.jack = !sample.jack; break;
        case 4: sample.external_power = !sample.external_power; break;
        case 5: sample.selected_filter = (int)(value % 3U); break;
        case 6: pilot_visitor_reset(&device); break;
        case 7: pilot_tap(&device); break;
        case 8: pilot_delivery_result(&device, value, true); break;
        default: break;
        }
        step(1U + (value >> 10U) % 70U);
        enum pilot_operation operation = act(audio, (value & 2U) != 0U);
        switch (operation) {
        case OPERATION_START_AUDIO:
            assert(!audio && (schedule.radio == RADIO_PAUSED || schedule.radio == RADIO_UNUSED));
            audio = true;
            break;
        case OPERATION_STOP_AUDIO:
            assert(audio);
            audio = false;
            break;
        case OPERATION_RESUME_RADIO:
        case OPERATION_SETUP:
        case OPERATION_PAUSE_RADIO:
            assert(!audio);
            break;
        case OPERATION_SUBMIT:
            assert(0);
            break;
        case OPERATION_NONE:
            break;
        }
        if (audio) {
            assert(schedule.radio == RADIO_PAUSED || schedule.radio == RADIO_UNUSED);
            microphone_block(32, index, output);
        }
        pilot_erase_step(&device, 512U);
        assert(device.display.volume <= 100 && device.display.filter <= 2 &&
               device.display.menu < PILOT_MENU_COUNT && device.display.demo < PILOT_DEMO_COUNT);
        assert(device.recording_samples <= PILOT_CLIP_SAMPLES && device.erase_until <= PILOT_CLIP_SAMPLES);
        if (device.mode == PILOT_REPLAY) {
            assert(device.playhead < device.recording_samples && !device.inputs.external_power);
        }
        if (device.mode == PILOT_DEMO || device.mode == PILOT_SETUP || device.mode == PILOT_ARMED) {
            assert(!device.recording_samples && !device.display.bpm_tenths);
        }
        if (pilot_output_enabled(&device, &controls)) {
            assert(device.inputs.headphones && device.display.volume && !device.warning);
            assert(!device.inputs.usb_inhibited);
            assert(!device.inputs.external_power || device.mode == PILOT_DEMO);
        }
        if (device.mode == PILOT_POWER_DOWN || device.mode == PILOT_FAULT) {
            reset();
            device.incremental_erasure = true;
            audio = false;
        }
    }
}

#define RUN(test) do { test(); puts("PASS " #test); } while (0)
int main(void)
{
    RUN(test_wake);
    RUN(test_preferences);
    RUN(test_contacts);
    RUN(test_detents);
    RUN(test_erasure);
    RUN(test_trace);
    RUN(test_cancelled_worker);
    RUN(test_worker_deadline);
    RUN(test_power_loss);
    RUN(test_radio);
    RUN(test_submit);
    RUN(test_gesture_context);
    RUN(test_abort_submission);
    RUN(test_output_interlocks);
    RUN(test_event_sequences);
    return 0;
}
