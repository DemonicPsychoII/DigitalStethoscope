#include "pilot.h"

#include <setjmp.h>
#include <stdio.h>
#include <string.h>

_Static_assert(PILOT_SAMPLE_RATE == 16000 && PILOT_BLOCK_SAMPLES == 64, "4 ms mono blocks");
_Static_assert(PILOT_CLIP_SAMPLES == 160000, "10 s local recording");
_Static_assert(PILOT_MENU_COUNT == 5 && PILOT_DEMO_COUNT == 3, "menu and demo counts");

static struct pilot_device device;
static struct audio_bpm_worker worker;
static struct pilot_action delivery;
static unsigned requests[PILOT_REQUEST_POWER_DOWN + 1];
static int16_t memory[160000 + 2], demos[3][160000];
static const unsigned demo_frequency[] = {80, 100, 125};
static uint32_t now;
static jmp_buf failure;
static unsigned failures;

#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr, "line %d, time %lu ms, mode %d: %s\n", \
            __LINE__, (unsigned long)now, (int)device.mode, #condition); \
    longjmp(failure, 1); \
} } while (0)

static struct pilot_display screen(void)
{
    struct pilot_display display;
    pilot_screen_snapshot(&device, &display);
    return display;
}

static void collect_requests(void)
{
    struct pilot_action action;
    while (pilot_take_action(&device, &action)) {
        CHECK(action.request > PILOT_REQUEST_NONE && action.request <= PILOT_REQUEST_POWER_DOWN);
        ++requests[action.request];
        CHECK(requests[action.request] == 1);
        if (action.request == PILOT_REQUEST_DELIVER)
            delivery = action;
    }
}

static void advance(uint32_t milliseconds)
{
    now += milliseconds;
    pilot_tick(&device, now);
    collect_requests();
}

static void boot(void)
{
    const int16_t *clips[] = {demos[0], demos[1], demos[2]};
    const struct pilot_inputs inputs = {.battery = 85, .headphones = true, .wireless = true};
    now = 1000;
    memset(requests, 0, sizeof requests);
    memset(memory, 0, sizeof memory);
    memory[0] = 1234;
    memory[160001] = -1234;
    audio_initializeBpmWorker(&worker);
    pilot_init(&device, memory + 1, clips, now);
    pilot_update_inputs(&device, inputs);
    CHECK(device.mode == PILOT_LIVE);
    advance(6000);
    CHECK(screen().screen == SCREEN_LIVE);
    CHECK(requests[PILOT_REQUEST_MEASURE] == 0 && requests[PILOT_REQUEST_DELIVER] == 0);
}

static struct audio_bpm_reports worker_step(void)
{
    struct audio_bpm_reports reports;
    audio_runBpmWorkerStep(&worker, &device.store, &device.signals, &reports);
    return reports;
}

/* The 80 Hz carrier has a 100 ms burst every 800 ms (75 BPM). */
static unsigned audio(unsigned samples, bool pulse)
{
    int32_t microphone[64], output[64], previous = 0;
    unsigned rising_edges = 0;
    CHECK(samples % 64 == 0);
    for (unsigned first = 0; first < samples; first += 64) {
        for (unsigned index = 0; index < 64; ++index) {
            unsigned sample = first + index;
            int32_t amplitude = sample % 12800 < 1600 ? 4096 : 64;
            microphone[index] = !pulse ? 0 : (sample % 200 < 100 ? amplitude : -amplitude) * 65536;
        }
        advance(4);
        if (pilot_audio_block(&device, microphone, output)) {
            struct audio_bpm_reports reports = worker_step();
            pilot_reports(&device, &reports);
        }
        collect_requests();
        for (unsigned index = 0; index < 64; ++index) {
            if (previous <= 0 && output[index] > 0)
                ++rising_edges;
            previous = output[index];
        }
    }
    return rising_edges;
}

static void click(void)
{
    pilot_button(&device, true);
    advance(60);
    pilot_button(&device, false);
    collect_requests();
}

static void single_click(void)
{
    click();
    advance(500);
}

static void choose(unsigned item)
{
    pilot_double_tap(&device);
    CHECK(screen().screen == SCREEN_MENU);
    CHECK(screen().menu == 0);
    for (unsigned position = 1; position <= item; ++position) {
        pilot_turn(&device, 1);
        CHECK(screen().menu == position);
    }
    single_click();
}

static void no_result(void)
{
    collect_requests();
    CHECK(requests[PILOT_REQUEST_DELIVER] == 0);
    CHECK(screen().screen != SCREEN_RECEIVED);
}

static void local_only(void)
{
    no_result();
    CHECK(requests[PILOT_REQUEST_MEASURE] == 0);
    CHECK(requests[PILOT_REQUEST_POWER_DOWN] == 0);
}

static void full_recording(void)
{
    single_click();
    CHECK(device.mode == PILOT_RECORD);
    audio(159936, true);
    CHECK(device.mode == PILOT_RECORD && device.recording_samples == 159936);
    audio(64, true);
    CHECK(device.mode == PILOT_REPLAY && device.recording_samples == 160000);
    audio(160000, false);
    CHECK(audio(1600, false));
    CHECK(device.mode == PILOT_REPLAY && device.playhead == 1600);
    advance(600001);
    CHECK(device.mode == PILOT_REPLAY);
    single_click();
    CHECK(device.mode == PILOT_LIVE);
    local_only();
    bool stored = false;
    for (unsigned index = 1; index <= 160000; ++index)
        stored |= memory[index] != 0;
    CHECK(stored);
    pilot_visitor_reset(&device);
    CHECK(device.mode == PILOT_LIVE && device.recording_samples == 0);
    for (unsigned index = 1; index <= 160000; ++index)
        CHECK(memory[index] == 0);
    choose(1);
    CHECK(device.mode != PILOT_REPLAY);
    local_only();
}

static void early_stop(void)
{
    pilot_tap(&device);
    audio(16000, true);
    single_click();
    CHECK(device.mode == PILOT_REPLAY && device.recording_samples == 16000);
    audio(16000, false);
    CHECK(audio(16000, false));
    pilot_tap(&device);
    CHECK(device.mode == PILOT_LIVE);
    choose(1);
    CHECK(device.mode == PILOT_REPLAY);
    CHECK(audio(16000, false));
    const struct audio_bpm_reports stale = {
        .hasOutcome = true,
        .outcome = {
            .sessionIdentity = device.identity, .kind = AUDIO_SESSION_OUTCOME_VALID,
            .beatsPerMinute = 75.0f, .sessionLengthSamples = 240000, .coveredSamples = 240000
        }
    };
    pilot_reports(&device, &stale);
    CHECK(device.mode == PILOT_REPLAY);
    local_only();
}

static void menu(void)
{
    click();
    advance(80);
    click();
    CHECK(screen().screen == SCREEN_MENU && screen().menu == 0);
    CHECK(device.mode == PILOT_LIVE);
    for (unsigned index = 1; index < 5; ++index) {
        pilot_turn(&device, 1);
        CHECK(screen().menu == index);
    }
    advance(3000);
    pilot_turn(&device, -1);
    CHECK(screen().menu == 3);
    advance(4999);
    CHECK(screen().screen == SCREEN_MENU);
    advance(1);
    CHECK(screen().screen == SCREEN_LIVE);
    choose(0);
    CHECK(device.mode == PILOT_LIVE && screen().screen == SCREEN_LIVE);
    choose(4);
    CHECK(device.mode == PILOT_PREFERENCES && screen().screen == SCREEN_SETTINGS);
    local_only();
}

static void demo(void)
{
    choose(2);
    CHECK(device.mode == PILOT_DEMO && screen().screen == SCREEN_DEMO);
    const unsigned first = screen().demo;
    for (unsigned index = 0; index < 3; ++index) {
        CHECK(screen().demo == first + index);
        unsigned cycles = audio(16000, false);
        CHECK(cycles >= demo_frequency[index] - 2 && cycles <= demo_frequency[index] + 2);
        single_click();
    }
    CHECK(screen().demo == first);
    advance(600001);
    CHECK(device.mode == PILOT_DEMO);
    local_only();
}

static void brief_hold(void)
{
    pilot_button(&device, true);
    advance(1999);
    pilot_button(&device, false);
    advance(500);
    CHECK(requests[PILOT_REQUEST_SETUP] == 0 && requests[PILOT_REQUEST_POWER_DOWN] == 0);
}

static void setup_hold(void)
{
    pilot_button(&device, true);
    advance(1999);
    CHECK(requests[PILOT_REQUEST_SETUP] == 0);
    advance(1);
    pilot_button(&device, false);
    advance(500);
    CHECK(device.mode == PILOT_SETUP && requests[PILOT_REQUEST_SETUP] == 1);
    CHECK(requests[PILOT_REQUEST_POWER_DOWN] == 0);
}

static void shutdown_hold(void)
{
    pilot_button(&device, true);
    advance(2000);
    advance(2999);
    CHECK(requests[PILOT_REQUEST_POWER_DOWN] == 0);
    advance(1);
    pilot_button(&device, false);
    advance(500);
    CHECK(device.mode == PILOT_POWER_DOWN && requests[PILOT_REQUEST_POWER_DOWN] == 1);
    CHECK(requests[PILOT_REQUEST_SETUP] == 0);
}

static void idle_shutdown(void)
{
    pilot_turn(&device, 1);
    advance(599999);
    CHECK(device.mode == PILOT_LIVE && requests[PILOT_REQUEST_POWER_DOWN] == 0);
    advance(1);
    CHECK(device.mode == PILOT_POWER_DOWN && requests[PILOT_REQUEST_POWER_DOWN] == 1);
}

static void start_measurement(void)
{
    choose(3);
    CHECK(device.mode == PILOT_ARMED);
    audio(16000, true);
    CHECK(device.mode == PILOT_ARMED);
    no_result();
    pilot_tap(&device);
    CHECK(device.mode == PILOT_MEASURE);
    no_result();
}

static struct audio_bpm_reports stop_measurement(unsigned samples, bool pulse)
{
    audio(samples, pulse);
    CHECK(device.mode == PILOT_MEASURE);
    no_result();
    pilot_tap(&device);
    struct audio_bpm_reports reports = worker_step();
    CHECK(device.mode != PILOT_MEASURE);
    CHECK(reports.hasOutcome && reports.outcome.sessionLengthSamples == samples);
    no_result();
    return reports;
}

static void uninterrupted_measurement(void)
{
    start_measurement();
    struct audio_bpm_reports reports = stop_measurement(600 * 16000 + 64, true);
    CHECK(requests[PILOT_REQUEST_POWER_DOWN] == 0);
    pilot_reports(&device, &reports);
    collect_requests();
}

static void short_measurement(void)
{
    start_measurement();
    struct audio_bpm_reports reports = stop_measurement(240000 - 64, true);
    CHECK(reports.outcome.kind == AUDIO_SESSION_OUTCOME_CANCELLED);
    pilot_reports(&device, &reports);
    no_result();
    advance(PILOT_DELIVERY_MS);
    no_result();
}

static void silent_measurement(void)
{
    start_measurement();
    struct audio_bpm_reports reports = stop_measurement(256000, false);
    CHECK(reports.outcome.kind == AUDIO_SESSION_OUTCOME_INVALID);
    pilot_reports(&device, &reports);
    no_result();
    advance(PILOT_DELIVERY_MS);
    no_result();
}

static struct audio_bpm_reports send_measurement(void)
{
    start_measurement();
    struct audio_bpm_reports reports = stop_measurement(240000, true);
    CHECK(reports.outcome.kind == AUDIO_SESSION_OUTCOME_VALID);
    struct audio_bpm_reports unrelated = reports;
    unrelated.outcome.sessionIdentity ^= 0x80000000U;
    pilot_reports(&device, &unrelated);
    no_result();
    pilot_reports(&device, &reports);
    collect_requests();
    CHECK(requests[PILOT_REQUEST_DELIVER] == 1);
    CHECK(delivery.identity == reports.outcome.sessionIdentity);
    CHECK(delivery.bpm_tenths == 750);
    CHECK(device.mode == PILOT_SEND && screen().screen == SCREEN_SENDING);
    return reports;
}

static void matching_receipt(void)
{
    send_measurement();
    pilot_delivery_result(&device, delivery.identity ^ 0x80000000U, true);
    CHECK(device.mode == PILOT_SEND && screen().screen == SCREEN_SENDING);
    pilot_delivery_result(&device, delivery.identity, true);
    CHECK(device.mode == PILOT_RECEIPT && screen().screen == SCREEN_RECEIVED);
    CHECK(screen().bpm_tenths == delivery.bpm_tenths);
    pilot_visitor_reset(&device);
    pilot_delivery_result(&device, delivery.identity, true);
    CHECK(device.mode == PILOT_LIVE && screen().bpm_tenths == 0);
    CHECK(screen().screen != SCREEN_RECEIVED);
}

static void no_resend(struct audio_bpm_reports reports)
{
    CHECK(device.mode == PILOT_REJECT && screen().screen == SCREEN_ERROR);
    collect_requests();
    pilot_delivery_result(&device, delivery.identity, true);
    CHECK(screen().screen != SCREEN_RECEIVED);
    pilot_reports(&device, &reports);
    collect_requests();
    CHECK(device.mode != PILOT_SEND && screen().screen != SCREEN_RECEIVED);
    struct pilot_inputs inputs = device.inputs;
    inputs.wireless = false;
    pilot_update_inputs(&device, inputs);
    advance(1000);
    inputs.wireless = true;
    pilot_update_inputs(&device, inputs);
    advance(2 * PILOT_DELIVERY_MS);
    CHECK(requests[PILOT_REQUEST_DELIVER] == 1);
    CHECK(screen().screen != SCREEN_RECEIVED);
}

static void rejected_receipt(void)
{
    struct audio_bpm_reports reports = send_measurement();
    pilot_delivery_result(&device, delivery.identity, false);
    no_resend(reports);
}

static void missing_receipt(void)
{
    struct audio_bpm_reports reports = send_measurement();
    advance(PILOT_DELIVERY_MS - 1);
    CHECK(device.mode == PILOT_SEND);
    advance(1);
    no_resend(reports);
}

static void run(const char *name, void (*test)(void))
{
    if (setjmp(failure)) {
        fprintf(stderr, "FAIL %s\n", name);
        ++failures;
        return;
    }
    boot();
    test();
    collect_requests();
    CHECK(memory[0] == 1234 && memory[160001] == -1234);
    printf("PASS %s\n", name);
}

int main(void)
{
    for (unsigned clip = 0; clip < 3; ++clip)
        for (unsigned index = 0; index < 160000; ++index)
            demos[clip][index] = (index * demo_frequency[clip] / 8000U) % 2 ? 4096 : -4096;

    run("automatic replay, inactivity and RAM erasure", full_recording);
    run("early stop and My recording", early_stop);
    run("double click, detents, timeout, Live and Settings", menu);
    run("three local demos and inactivity", demo);
    run("release before two seconds", brief_hold);
    run("two-second Wi-Fi gesture", setup_hold);
    run("five-second shutdown gesture", shutdown_hold);
    run("ten-minute idle shutdown", idle_shutdown);
    run("active measurement survives idle timeout", uninterrupted_measurement);
    run("below fifteen seconds", short_measurement);
    run("silence", silent_measurement);
    run("session identity, receipt and reset", matching_receipt);
    run("negative receipt", rejected_receipt);
    run("missing receipt", missing_receipt);
    return failures != 0;
}
