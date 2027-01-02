static void apply_controls(void);
#define main stream_test_main
#include "stream_mock.inc"
#undef main
#include "controls.h"
#include "schedule.h"
#include "metrics.h"
#include "access.h"

enum exercise { RESTART_DEMO, CANCEL_CLIP, COMPLETE_CLIP, INTERRUPT_USB };
static enum exercise exercise;
static int16_t recording[PILOT_CLIP_SAMPLES];
static int16_t heart[PILOT_CLIP_SAMPLES];
static const int16_t *const clips[] = {heart, heart, heart};
static struct pilot_device instrument;
static struct pilot_controls controls;
static struct board_sample sample = {.jack = true, .battery_percent = 85};
static struct pilot_schedule schedule;
static bool stream_allowed, locked;
static int cutoff, terminating, stream_request, stream_ended;
static int audio_running, audio_active, audio_stopping, audio_progress;
static uint32_t first_request, first_block, first_receive, first_record, first_audible;
static uint32_t usb_at, restart_at, volume_at, next_detent = 170;
static unsigned notifications, detents, restarted_blocks, prior_offset, peak, matched;
static bool demo_selected;

#define ARG_UNUSED(x) (void)(x)
#define K_FOREVER (-1)

static void lock_state(void)
{
    assert(!locked);
    locked = true;
}

static void unlock_state(void)
{
    assert(locked);
    locked = false;
}

static void notify_estimator(void)
{
    ++notifications;
}

static void report_fault(const char *reason)
{
    fprintf(stderr, "Unexpected worker fault: %s\n", reason);
    abort();
}

void access_forget(void *bytes, unsigned size)
{
    memset(bytes, 0, size);
}

static int atomic_get(const int *value) { return *value; }
static void atomic_set(int *value, int replacement) { *value = replacement; }
static void atomic_clear(int *value) { *value = 0; }
static void k_sem_give(int *value) { *value = 1; }

static int k_sem_take(int *value, int timeout)
{
    assert(value == &stream_request && timeout == K_FOREVER);
    while (!*value && !terminating) {
        test_tick();
    }
    *value = 0;
    return 0;
}

static void mark_progress(int *stamp)
{
    assert(stamp == &audio_progress);
    *stamp = (int)test_TimeMs;
    if (terminating || !test_Input.running || !stream_allowed) {
        return;
    }
    if (!first_block) {
        first_block = (uint32_t)test_TimeMs;
        if (exercise == CANCEL_CLIP) {
            assert(instrument.mode == PILOT_LIVE && !instrument.recording_samples);
            terminating = 1;
        }
    }
    if (exercise == RESTART_DEMO && restart_at) {
        if (!restarted_blocks) {
            assert(instrument.fade_position == 64 && instrument.display.volume == 3);
            for (unsigned index = 0; index < 128; ++index) {
                assert(test_LastOutput[index] == 0);
            }
        }
        if (++restarted_blocks == 12) {
            terminating = 1;
        }
    }
}

#include "audio_worker.inc"

static void check_drained_block(uint32_t now)
{
    if (!restarted_blocks || !test_Output.running || !test_Output.count || first_audible) {
        return;
    }
    const int32_t *block = test_Output.waiting[0];
    unsigned equal = 0;
    for (unsigned index = 0; index < 64; ++index) {
        assert(block[2 * index] == block[2 * index + 1]);
        if (block[2 * index] == (int32_t)heart[prior_offset + index] * 65536) {
            ++equal;
        }
        unsigned magnitude = (unsigned)abs(block[2 * index] / 65536);
        if (magnitude > peak) {
            peak = magnitude;
        }
    }
    if (peak) {
        matched = equal;
        first_audible = now;
        assert(instrument.display.volume == 3 && instrument.fade_position < 1500);
        assert(peak < 500 && equal <= 1);
    }
}

static void restart_demo(uint32_t now)
{
    if (detents < 34 && now >= next_detent) {
        sample.detents = 1;
        ++detents;
        next_detent += 48;
    }
    sample.key = (now >= 2110 && now < 2180) || (now >= 2250 && now < 2320) ||
                 (now >= 2630 && now < 2700);
    if (instrument.menu_open && now >= 2440 && !demo_selected) {
        sample.detents = 2;
        demo_selected = true;
    }
    if (!usb_at && instrument.mode == PILOT_DEMO && instrument.playhead == 2147 * 64) {
        assert(instrument.display.volume == 100 && instrument.fade_position == 4000);
        usb_at = now;
        prior_offset = instrument.playhead - 64;
        sample.external_power = true;
    }
    if (usb_at && now - usb_at >= 400 && !volume_at) {
        volume_at = now;
        sample.detents = 1;
    }
    check_drained_block(now);
}

static void check_clip(uint32_t now)
{
    if (instrument.mode == PILOT_RECORD) {
        struct pilot_display display;
        pilot_screen_snapshot(&instrument, &display);
        if (!first_request) {
            first_request = now;
        }
        assert(pilot_recording_active(&instrument) == (instrument.recording_samples != 0));
        if (!instrument.recording_samples) {
            assert(display.screen == SCREEN_LIVE && !strcmp(display.notice, "Preparing clip"));
        } else {
            assert(display.screen == SCREEN_RECORD && first_block);
            if (!first_record) {
                first_record = now;
            }
        }
    } else {
        assert(!pilot_recording_active(&instrument));
        if (exercise == COMPLETE_CLIP && instrument.mode == PILOT_REPLAY) {
            assert(first_record && instrument.recording_samples);
            terminating = 1;
        }
    }
}

static void apply_controls(void)
{
    uint32_t now = (uint32_t)test_TimeMs;
    assert(!locked && now < 30000);
    if (!first_receive && test_Input.running) {
        first_receive = now - 4;
    }
    if (exercise == RESTART_DEMO) {
        restart_demo(now);
    } else if (exercise == INTERRUPT_USB) {
        if (now >= 250 && !usb_at) {
            sample.external_power = true;
            usb_at = now;
        }
    } else {
        uint32_t stop = exercise == CANCEL_CLIP ? 810 : 1810;
        sample.key = (now >= 120 && now < 200) || (now >= stop && now < stop + 90);
    }
    pilot_apply_inputs(&instrument, &controls, &sample, false, now);
    sample.detents = 0;
    enum pilot_operation operation = pilot_next_operation(&instrument, &schedule, audio_active, false);
    if (operation == OPERATION_START_AUDIO) {
        stream_allowed = true;
        audio_active = 1;
        stream_request = 1;
        if (usb_at) {
            restart_at = now;
        }
    } else if (operation == OPERATION_STOP_AUDIO) {
        stream_allowed = false;
    } else {
        assert(operation == OPERATION_NONE);
    }
    if (exercise == CANCEL_CLIP || exercise == COMPLETE_CLIP) {
        check_clip(now);
    }
    if (exercise == INTERRUPT_USB && usb_at && !audio_active) {
        terminating = 1;
    }
}

int main(int argc, char **argv)
{
    assert(argc == 3);
    exercise = !strcmp(argv[1], "restart") ? RESTART_DEMO :
               !strcmp(argv[1], "cancel") ? CANCEL_CLIP :
               !strcmp(argv[1], "record") ? COMPLETE_CLIP : INTERRUPT_USB;
    FILE *input = fopen(argv[2], "rb");
    assert(input && fread(heart, sizeof(*heart), PILOT_CLIP_SAMPLES, input) == PILOT_CLIP_SAMPLES);
    fclose(input);
    pilot_init(&instrument, recording, clips, 0);
    instrument.incremental_erasure = true;
    const uint8_t defaults[3] = {1, 0, 0};
    pilot_restore(&instrument, &controls, defaults);
    apply_controls();
    run_audio(NULL, NULL, NULL);
    assert(stream_ended && !audio_active);
    assert((notifications != 0) == (exercise != INTERRUPT_USB));
    if (exercise == INTERRUPT_USB) {
        assert(usb_at && !first_receive && !test_Captured && !instrument.sampled);
        printf("{\"USB_ms\":%u,\"RX_blocks\":%u}\n", usb_at, test_Captured);
    } else if (exercise == RESTART_DEMO) {
        assert(restarted_blocks == 12 && first_audible > volume_at && volume_at > restart_at);
        printf("{\"USB_ms\":%u,\"restart_ms\":%u,\"detent_ms\":%u,\"output_ms\":%u,"
               "\"first_nonzero_peak_int16\":%u,\"matching_prior_samples\":%u}\n",
               usb_at, restart_at, volume_at, first_audible, peak, matched);
    } else {
        assert(first_request && first_receive > first_request && first_block > first_receive);
        if (exercise == CANCEL_CLIP) {
            assert(!first_record && !instrument.recording_samples);
        } else {
            assert(first_record >= first_block && first_record <= first_block + 4);
        }
        printf("{\"request_ms\":%u,\"first_block_ms\":%u,\"record_indicator_ms\":%u,"
               "\"clip_samples\":%u}\n", first_request, first_block, first_record, instrument.recording_samples);
    }
    return 0;
}
