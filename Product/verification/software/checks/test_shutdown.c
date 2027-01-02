/* Drive the shutdown sequence and generated communication worker with a simulated clock. */
#include "controls.h"
#include "schedule.h"
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>

#define ARG_UNUSED(x) (void)(x)
#define LOG_ERR(...) ((void)0)
#define K_MSEC(x) (x)
#define SYS_REBOOT_COLD 1
#define atomic_get(value) (*(value))
#define atomic_set(value, next) (*(value) = (next))

typedef uint32_t atomic_t;
typedef uint32_t atomic_val_t;
enum { COMMUNICATION_EVENT_LISTENING_STARTED, COMMUNICATION_STATE_OFFLINE };
static int stream_request, worker_signal, stream_ended, estimator_ended, display_ended;
static int watchdog, supervisor_thread, communication_State;
static atomic_t audio_active, audio_running, audio_stopping, audio_progress, control_progress;
static atomic_t terminating, cutoff, pilotShutdownRequested, pilotShutdownComplete;
static uint32_t now, remaining;
static bool analysis_timeout, display_timeout, radio_timeout, saved, powered_down;
static int wifi_result;
static jmp_buf reboot;
static bool storage_ready = true, communication_started = true;
static int16_t recording[PILOT_CLIP_SAMPLES];
static uint8_t saved_preferences[3];
static struct pilot_device instrument;
static struct pilot_controls controls;
static struct pilot_schedule schedule;

static uint32_t k_uptime_get_32(void) { return now; }
static void k_msleep(uint32_t delay) { now += delay; }
static void k_sem_give(int *signal) { *signal = 1; }

static int k_sem_take(int *signal, uint32_t timeout)
{
    if (signal == &stream_ended) {
        assert(terminating);
        if (remaining > timeout) {
            remaining -= timeout;
            now += timeout;
            return -1;
        }
        now += remaining;
        remaining = 0;
        audio_active = 0;
        return 0;
    }
    if ((signal == &display_ended && display_timeout) ||
        (signal == &estimator_ended && analysis_timeout)) {
        now += timeout;
        return -1;
    }
    return 0;
}

static int wifi_init(void) { return wifi_result; }
static void communication_setState(int state) { communication_State = state; }
static void communication_loadServerProfile(void) {}
static void communication_loadRegistration(void) {}
static void communication_connectAtBoot(void) {}
static void communication_runIdleCycle(void) { pilotShutdownRequested = 1; }
static void pilot_finishRadio(void) { pilotShutdownComplete = 1; }
static void pilot_radio_shutdown(void) { pilotShutdownRequested = 1; }
static int communication_postEvent(int event) { return event == COMMUNICATION_EVENT_LISTENING_STARTED ? 0 : -1; }
static int communication_waitForWiFiStop(int timeout) { ARG_UNUSED(timeout); return radio_timeout ? -1 : 0; }
static int pilot_stream_inhibit(void) { return 0; }
static void access_clear(void) {}
static void board_clear_frames(void) {}
static void board_power_down(void) { powered_down = true; }
static void sys_reboot(int type) { longjmp(reboot, type); }
static void k_thread_abort(int thread) { ARG_UNUSED(thread); }
static int wdt_disable(int device) { return device; }
static void wait_for_start(void) {}

static int storage_write(const char *key, const void *value, size_t size)
{
    assert(strcmp(key, "pilot/ui") == 0 && value != NULL && size == sizeof(saved_preferences));
    saved = true;
    return 0;
}

#include "shutdown.inc"

static void prepare(void)
{
    instrument = (struct pilot_device){.mode = PILOT_POWER_DOWN};
    controls.last_volume = 40;
    schedule.radio = RADIO_PAUSED;
    memset(recording, 0x55, sizeof(recording));
    saved = powered_down = analysis_timeout = display_timeout = radio_timeout = false;
    terminating = cutoff = audio_running = audio_stopping = 0;
    audio_active = 1;
    control_progress = audio_progress = now = UINT32_MAX - 100U;
    assert(!expired(&audio_progress, AUDIO_START_TIMEOUT_MS));
    remaining = 0;
    pilotShutdownRequested = 0;
    pilotShutdownComplete = 1;
    communication_State = 0;
}

static bool power_off(void)
{
    if (setjmp(reboot) == 0) {
        stop_instrument(true);
        assert(powered_down);
        return true;
    }
    assert(powered_down);
    return false;
}

static bool erased(void)
{
    for (size_t i = 0; i < PILOT_CLIP_SAMPLES; ++i) {
        if (recording[i] != 0) {
            return false;
        }
    }
    return true;
}

int main(void)
{
    prepare();
    remaining = 1378;
    bool started = power_off() && saved && erased();
    printf("%s shutdown during a healthy codec start across clock wrap\n", started ? "PASS" : "FAIL");
    prepare();
    wifi_result = -1;
    pilotShutdownComplete = 0;
    communication_thread(NULL, NULL, NULL);
    bool offline = power_off() && saved && communication_State == COMMUNICATION_STATE_OFFLINE &&
                   now == UINT32_MAX - 100U;
    printf("%s offline Wi-Fi startup needs no radio acknowledgement delay\n", offline ? "PASS" : "FAIL");
    bool cleared = true;
    for (unsigned fault = 1; fault < 16; ++fault) {
        prepare();
        display_timeout = (fault & 1U) != 0;
        analysis_timeout = (fault & 2U) != 0;
        radio_timeout = (fault & 4U) != 0;
        cutoff = (fault & 8U) != 0;
        if (power_off() || !erased() || saved) {
            cleared = false;
        }
    }
    printf("%s stopped audio is erased despite unrelated shutdown failures\n", cleared ? "PASS" : "FAIL");
    for (unsigned phase = 0; phase < 3; ++phase) {
        prepare();
        audio_running = phase == 1;
        audio_stopping = phase == 2;
        remaining = 30000;
        uint32_t start = now;
        assert(!power_off() && !saved && !erased());
        assert(now - start <= AUDIO_STOP_TIMEOUT_MS + (phase == 0 ? AUDIO_START_TIMEOUT_MS : 0U));
    }
    puts("PASS stuck audio has a bounded wait and no concurrent erase");
    return started && offline && cleared ? 0 : 1;
}
