#include "access.h"
#include "metrics.h"
#include "monitor.h"
#include "board.h"
#include "communication.h"
#include "pilot.h"
#include "pilot_stream.h"
#include "schedule.h"
#include "storage.h"
#include "wifi.h"

#include <errno.h>
#include <string.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/reboot.h>

#define EXTERNAL_STORAGE __attribute__((section(".ext_ram.bss"), aligned(8)))
#define POWER_TIMEOUT_MS 2500U
#define PANEL_TIMEOUT_MS 2000U
#define AUDIO_STALL_MS 250U
#define AUDIO_START_TIMEOUT_MS 5000U
#define AUDIO_STOP_TIMEOUT_MS 800U
#define DISPLAY_FRAME_MS 33U
#define DISPLAY_DIM_MS 45000U
#define SETUP_TIMEOUT_MS 300000U

extern const int16_t pilot_heart[], pilot_murmur[], pilot_breathing[];
extern void pilot_radio_shutdown(void);
extern bool pilot_radio_stopped(void);
static const int16_t *const clips[] = {pilot_heart, pilot_murmur, pilot_breathing};
static int16_t recording[PILOT_CLIP_SAMPLES] EXTERNAL_STORAGE;
/* Keep the correlation accumulator and working windows in on-chip RAM. */
static struct audio_bpm_worker estimator;
static struct pilot_monitor estimation;
static struct pilot_device instrument;
static struct pilot_controls controls;
static struct board_sample sample;
static struct pilot_schedule schedule;
static uint8_t saved_preferences[3];
static bool storage_ready;
static bool communication_started;
static bool stream_allowed;

static atomic_t radio_connected;
static atomic_t setup_open;
static atomic_t setup_closed;
static atomic_t setup_failed;
static atomic_t setup_connected;
static atomic_t radio_broken;
static atomic_t boot_progress;
static atomic_t panel_ready;
static atomic_t operating;
static atomic_t terminating;
static atomic_t cutoff;
static atomic_t audio_active;
static atomic_t audio_running;
static atomic_t audio_stopping;
static atomic_t audio_progress;
static atomic_t panel_progress;
static atomic_t control_progress;
static const struct device *const watchdog = DEVICE_DT_GET(DT_NODELABEL(wdt0));
static int watchdog_channel;

K_MUTEX_DEFINE(state_lock);
K_SEM_DEFINE(worker_signal, 0, 1);
K_SEM_DEFINE(stream_request, 0, 1);
K_SEM_DEFINE(stream_ended, 0, 1);
K_SEM_DEFINE(display_ended, 0, 1);
K_SEM_DEFINE(estimator_ended, 0, 1);

static void lock_state(void)
{
    (void)k_mutex_lock(&state_lock, K_FOREVER);
}

static void unlock_state(void)
{
    (void)k_mutex_unlock(&state_lock);
}

static void mark_progress(atomic_t *stamp)
{
    atomic_set(stamp, (atomic_val_t)k_uptime_get_32());
}

static bool expired(atomic_t *stamp, uint32_t limit)
{
    uint32_t last = (uint32_t)atomic_get(stamp);
    return k_uptime_get_32() - last >= limit;
}

static int start_watchdog(void)
{
    const struct wdt_timeout_cfg config = {
        .window = {.min = 0, .max = 4000},
        .flags = WDT_FLAG_RESET_SOC,
    };
    if (!device_is_ready(watchdog)) {
        return -ENODEV;
    }
    watchdog_channel = wdt_install_timeout(watchdog, &config);
    if (watchdog_channel < 0) {
        return watchdog_channel;
    }
    return wdt_setup(watchdog, 0);
}

static void run_supervisor(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);
    for (;;) {
        k_msleep(20);
        uint32_t audio_limit = atomic_get(&audio_stopping) ? AUDIO_STOP_TIMEOUT_MS :
                               atomic_get(&audio_running) ? AUDIO_STALL_MS : AUDIO_START_TIMEOUT_MS;
        bool stalled = expired(&control_progress, POWER_TIMEOUT_MS) ||
            (!atomic_get(&terminating) && pilot_worker_stalled(&estimation, k_uptime_get_32())) ||
            (!atomic_get(&terminating) && expired(&panel_progress, PANEL_TIMEOUT_MS)) ||
            (atomic_get(&audio_active) && expired(&audio_progress, audio_limit));
        if (stalled || wdt_feed(watchdog, watchdog_channel) != 0) {
            /* The SPI driver can poll forever. This path takes no state, SPI or I2C lock. */
            atomic_set(&cutoff, 1);
            (void)pilot_stream_inhibit();
            board_release_power();
            return;
        }
    }
}

static void report_fault(const char *reason)
{
    (void)pilot_stream_inhibit();
    lock_state();
    pilot_fault(&instrument, reason);
    stream_allowed = false;
    unlock_state();
}

static void radio_feedback(enum feedback_code code)
{
    switch (code) {
    case FEEDBACK_WIFI_CONNECTED:
        if (atomic_get(&setup_open)) {
            /* The phone still needs the hotspot to display the result. */
            atomic_set(&setup_connected, 1);
            atomic_clear(&setup_open);
        } else {
            atomic_set(&radio_connected, 1);
        }
        break;
    case FEEDBACK_WIFI_CONNECTING:
    case FEEDBACK_RECONNECT_FAILURE:
    case FEEDBACK_JOIN_FAILURE:
        atomic_clear(&radio_connected);
        break;
    case FEEDBACK_PORTAL_OPEN:
        atomic_clear(&radio_connected);
        atomic_set(&setup_open, 1);
        break;
    case FEEDBACK_WIFI_CLEANUP_FAILURE:
        atomic_set(&radio_broken, 1);
        atomic_clear(&setup_open);
        atomic_clear(&radio_connected);
        break;
    case FEEDBACK_HOTSPOT_START_FAILURE:
    case FEEDBACK_SCAN_FAILURE:
    case FEEDBACK_WIFI_SETTINGS_SAVE_FAILURE:
        atomic_set(&setup_failed, 1);
        atomic_clear(&setup_open);
        atomic_clear(&radio_connected);
        break;
    case FEEDBACK_NONE:
        /* Closing setup returns to local listening. Yield before any server work begins. */
        (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STARTED);
        if (atomic_get(&setup_connected)) {
            atomic_set(&radio_connected, 1);
            atomic_set(&setup_closed, 1);
        } else if (atomic_get(&setup_open)) {
            atomic_clear(&setup_open);
            atomic_set(&setup_closed, 1);
        }
        break;
    default:
        break;
    }
}

static void notify_estimator(void)
{
    pilot_notify_worker(&estimation, k_uptime_get_32(), timing_cycle());
    k_sem_give(&worker_signal);
}

static bool stream_permitted(void)
{
    lock_state();
    bool permitted = stream_allowed && !atomic_get(&terminating) && !atomic_get(&cutoff) &&
                     pilot_needs_audio(&instrument);
    unlock_state();
    return permitted;
}

static bool lock_clip_source(void)
{
    lock_state();
    if (pilot_clip_selected(&instrument)) {
        return true;
    }
    unlock_state();
    return false;
}

static void run_audio(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);
    for (;;) {
        (void)k_sem_take(&stream_request, K_FOREVER);
        if (atomic_get(&terminating)) {
            break;
        }
        int status = pilot_stream_initialize();
        bool running = false;
        if (!status && stream_permitted()) {
            status = pilot_stream_start_guarded(stream_permitted);
            running = status == 0;
            if (status == -ECANCELED) {
                status = 0;
            }
        }
        if (running) {
            timing_audio_start();
        }
        bool clip_expected = false;
        while (running && !status && !atomic_get(&terminating)) {
            int32_t microphone[PILOT_BLOCK_SAMPLES];
            int32_t output[PILOT_BLOCK_SAMPLES] = {0};
            uint64_t processor_start = timing_processor();
            bool clip_locked = false;
            /* A prior clip block is a hint. RX can wait while the source changes. */
            status = clip_expected ?
                pilot_stream_receive_selected(microphone, &clip_locked, lock_clip_source, unlock_state) :
                pilot_stream_receive(microphone);
            if (status) {
                break;
            }
            if (!clip_locked) {
                lock_state();
            }
            bool stop = !stream_allowed || instrument.mode == PILOT_FAULT ||
                        instrument.mode == PILOT_POWER_DOWN;
            if (!stop && instrument.mode == PILOT_MEASURE && !instrument.session_open) {
                instrument.mode_since = instrument.now;
            }
            bool wake = !stop && pilot_audio_block(&instrument, clip_locked ? NULL : microphone, output);
            clip_expected = !stop && pilot_clip_selected(&instrument);
            bool mute = stop || !pilot_output_enabled(&instrument, &controls);
            if (wake) {
                notify_estimator();
            }
            unlock_state();
            access_forget(microphone, sizeof(microphone));
            if (stop) {
                break;
            }
            status = pilot_stream_set_muted(mute);
            if (!status) {
                status = pilot_stream_transmit(output);
            }
            access_forget(output, sizeof(output));
            mark_progress(&audio_progress);
            if (!status) {
                timing_audio_block(processor_start);
            }
            atomic_set(&audio_running, 1);
        }
        mark_progress(&audio_progress);
        atomic_set(&audio_stopping, 1);
        int stopped = pilot_stream_stop();
        if (status || stopped) {
            report_fault("Audio fault");
        }
        atomic_clear(&audio_running);
        atomic_clear(&audio_stopping);
        atomic_clear(&audio_active);
        if (status || stopped || atomic_get(&terminating)) {
            break;
        }
    }
    atomic_clear(&audio_active);
    k_sem_give(&stream_ended);
}

static void run_estimator(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);
    uint32_t previous = 0;
    for (;;) {
        struct audio_bpm_reports reports;
        struct audio_bpm_signals pending;
        (void)k_sem_take(&worker_signal, K_FOREVER);
        if (atomic_get(&terminating)) {
            break;
        }
        lock_state();
        uint32_t signal = pilot_claim_worker(&estimation);
        uint32_t identity = instrument.identity;
        bool active = instrument.session_open || instrument.mode == PILOT_ANALYZE;
        if (active) {
            pilot_collect_signals(&instrument, &pending);
        }
        unlock_state();
        if (previous != identity) {
            access_forget(&estimator, sizeof(estimator));
            audio_initializeBpmWorker(&estimator);
            previous = identity;
        }
        if (!active) {
            pilot_complete_worker(&estimation);
            continue;
        }
        uint64_t processor_start = timing_processor();
        audio_runBpmWorkerStep(&estimator, &instrument.store, &pending, &reports);
        access_forget(&pending, sizeof(pending));
        lock_state();
        if (identity == instrument.identity) {
            uint32_t window_end = estimator.lastHandledCount * BPM_SAMPLES_PER_ENVELOPE_VALUE;
            if (reports.hasValidityUpdate &&
                (window_end > instrument.sampled ||
                 instrument.sampled - window_end > 2U * PILOT_SAMPLE_RATE)) {
                reports.validityUpdate.accepted = false;
            }
            pilot_reports(&instrument, &reports);
            if (reports.hasValidityUpdate && instrument.last_valid_sample) {
                instrument.last_valid_sample = window_end;
            }
        }
        unlock_state();
        if (reports.hasValidityUpdate) {
            timing_worker_update(processor_start, signal);
        }
        pilot_complete_worker(&estimation);
        access_forget(&reports, sizeof(reports));
    }
    access_forget(&estimator, sizeof(estimator));
    k_sem_give(&estimator_ended);
}

static const char *connection_status(void)
{
    if (!communication_started) {
        return storage_ready ? "Starting" : "Storage fault";
    }
    switch (access_state_get()) {
    case ACCESS_NO_NETWORK: return "Set up Wi-Fi";
    case ACCESS_NO_PROFILE: return "No profile";
    case ACCESS_UNAVAILABLE: return "Wi-Fi fault";
    case ACCESS_REGISTERING: return "Registering";
    case ACCESS_VERIFYING: return instrument.inputs.wireless ? "Verifying" : "Connecting";
    case ACCESS_READY: return instrument.inputs.wireless ? NULL : "Connecting";
    default: return "Starting";
    }
}

static void run_display(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);
    if (board_panel_start() != 0) {
        atomic_set(&panel_ready, -1);
        k_sem_give(&display_ended);
        return;
    }
    atomic_set(&panel_ready, 1);
    unsigned last_brightness = 0;
    while (!atomic_get(&terminating) && !atomic_get(&cutoff)) {
        uint32_t start = k_uptime_get_32();
        struct pilot_display screen = {
            .screen = SCREEN_STARTUP,
            .progress = (unsigned)atomic_get(&boot_progress),
            .notice = "Starting",
        };
        bool dim = false;
        if (atomic_get(&operating)) {
            lock_state();
            pilot_screen_snapshot(&instrument, &screen);
            if (screen.screen == SCREEN_CONNECTED) {
                screen.notice = connection_status();
            }
            dim = instrument.mode == PILOT_LIVE && !instrument.pressed &&
                  !instrument.menu_open && !instrument.warning &&
                  !(instrument.exhibition && instrument.inputs.external_power) &&
                  instrument.now - instrument.last_action >= DISPLAY_DIM_MS;
            unlock_state();
        }
        if (screen.screen == SCREEN_OFF) {
            break;
        }
        char key[ACCESS_KEY_LENGTH + 1U] = {0};
        if (screen.screen == SCREEN_WIFI_SETUP) {
            screen.notice = atomic_get(&setup_connected) ? "Wi-Fi saved" :
                            atomic_get(&setup_open) && access_read(key) ? key : "Preparing";
        }
        int result = board_render(&screen);
        access_forget(key, sizeof(key));
        unsigned brightness = dim ? 20U : 100U;
        if (!result && brightness != last_brightness && !atomic_get(&terminating)) {
            result = board_set_brightness(brightness);
            last_brightness = brightness;
        }
        if (result) {
            atomic_set(&panel_ready, -1);
            if (atomic_get(&operating)) {
                report_fault("Screen fault");
            }
            break;
        }
        mark_progress(&panel_progress);
        uint32_t duration = k_uptime_get_32() - start;
        k_msleep(duration < DISPLAY_FRAME_MS ? DISPLAY_FRAME_MS - duration : 1U);
    }
    k_sem_give(&display_ended);
}

K_THREAD_DEFINE(supervisor_thread, 1792, run_supervisor, NULL, NULL, NULL, 1, 0, SYS_FOREVER_MS);
K_THREAD_DEFINE(audio_thread, 5120, run_audio, NULL, NULL, NULL, 4, 0, SYS_FOREVER_MS);
K_THREAD_DEFINE(estimator_thread, 4608, run_estimator, NULL, NULL, NULL, 7, 0, SYS_FOREVER_MS);
K_THREAD_DEFINE(display_thread, 4096, run_display, NULL, NULL, NULL, 11, 0, SYS_FOREVER_MS);

static void submit_delivery(void)
{
    const struct pilot_action *action = &schedule.delivery;
    uint64_t uptime_ms = (uint64_t)k_uptime_get();
    uint32_t elapsed = (uint32_t)uptime_ms - action->stop_ms;
    bool admitted = false;
    if (communication_started && elapsed < PILOT_DELIVERY_MS && elapsed <= uptime_ms &&
        wifi_isConnected()) {
        const struct communication_delivery delivery = {
            .measurementEndMonotonicMicroseconds = (uptime_ms - elapsed) * 1000ULL,
            .kind = COMMUNICATION_DELIVERY_HEART_RATE,
            .heartRateScaled = action->bpm_tenths,
            .heartRateDecimalPlaces = 1U,
        };
        k_timepoint_t deadline = sys_timepoint_calc(K_MSEC(PILOT_DELIVERY_MS - elapsed));
        admitted = communication_submitDelivery(&delivery, deadline) == 0;
    }
    if (admitted) {
        /* Admission transfers the listening lease directly to the delivery job. */
        schedule.radio = RADIO_ACTIVE;
    } else {
        pilot_delivery_result(&instrument, action->identity, false);
    }
}

static void request_setup(void)
{
    atomic_clear(&setup_failed);
    atomic_clear(&setup_open);
    atomic_clear(&setup_closed);
    atomic_clear(&setup_connected);
    atomic_clear(&radio_connected);
    schedule.setup_requested = false;
    (void)communication_postEvent(COMMUNICATION_EVENT_SETUP_REQUESTED);
}

static void service_hardware(void)
{
    if (schedule.submitted_id && instrument.mode == PILOT_SEND) {
        enum communication_delivery_outcome outcome = communication_getDeliveryOutcome();
        if (outcome != COMMUNICATION_DELIVERY_PENDING) {
            pilot_delivery_result(&instrument, schedule.submitted_id,
                                  outcome == COMMUNICATION_DELIVERY_DELIVERED);
        }
    }
    if (instrument.mode == PILOT_SETUP && !schedule.setup_requested &&
        instrument.action.request != PILOT_REQUEST_SETUP) {
        if (atomic_get(&setup_connected) || atomic_get(&setup_open)) {
            instrument.request_inflight = false;
        }
        if (atomic_get(&setup_failed) ||
            (communication_started && access_state_get() == ACCESS_UNAVAILABLE)) {
            pilot_setup_failed(&instrument, "Wi-Fi fault");
        } else if (atomic_get(&setup_closed) ||
                   instrument.now - instrument.mode_since >= SETUP_TIMEOUT_MS) {
            pilot_tap(&instrument);
        }
    }
    if (atomic_get(&radio_broken)) {
        pilot_fault(&instrument, "Radio fault");
    }
    bool stopped = schedule.radio == RADIO_PAUSING &&
                   (!communication_started || communication_waitForWiFiStop(K_NO_WAIT) == 0);
    enum pilot_operation operation = pilot_next_operation(&instrument, &schedule,
        atomic_get(&audio_active) != 0, stopped);
    switch (operation) {
    case OPERATION_START_AUDIO:
        stream_allowed = true;
        mark_progress(&audio_progress);
        atomic_set(&audio_active, 1);
        k_sem_give(&stream_request);
        break;
    case OPERATION_STOP_AUDIO:
        stream_allowed = false;
        break;
    case OPERATION_PAUSE_RADIO:
        access_clear();
        if (communication_started) {
            (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STARTED);
        }
        break;
    case OPERATION_RESUME_RADIO:
        if (!storage_ready) {
            pilot_setup_failed(&instrument, "Storage fault");
            schedule.radio = RADIO_UNUSED;
            break;
        }
        if (communication_started) {
            (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);
        }
        if (schedule.setup_requested) {
            request_setup();
        }
        /* With only local playback or listening the network service stays dormant. */
        if (!communication_started) {
            communication_setFeedbackHandler(radio_feedback);
            communication_init();
            communication_started = true;
        }
        break;
    case OPERATION_SETUP:
        request_setup();
        break;
    case OPERATION_SUBMIT:
        submit_delivery();
        break;
    default:
        break;
    }
}

static void wait_for_start(void)
{
    while (board_key() == 1) {
        k_msleep(10);
    }
    struct pilot_contact key = {0};
    for (;;) {
        int level = board_key();
        if (pilot_debounce(&key, level, k_uptime_get_32(), 30U) && level == 1) {
            sys_reboot(SYS_REBOOT_COLD);
        }
        k_msleep(10);
    }
}

static void stop_instrument(bool running)
{
    atomic_set(&terminating, 1);
    mark_progress(&control_progress);
    bool finished = !running;
    if (running) {
        k_sem_give(&stream_request);
        k_sem_give(&worker_signal);
        if (communication_started && schedule.radio == RADIO_ACTIVE) {
            (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STARTED);
        }
        /* A muted start can outlast the normal stop deadline. Keep the supervisor's
         * original startup deadline and let the worker finish its guarded shutdown. */
        bool audio_done = false;
        while (atomic_get(&audio_active) && !atomic_get(&audio_running) &&
               !atomic_get(&audio_stopping) && !atomic_get(&cutoff) &&
               !expired(&audio_progress, AUDIO_START_TIMEOUT_MS)) {
            if (k_sem_take(&stream_ended, K_MSEC(20)) == 0) {
                audio_done = true;
                break;
            }
            mark_progress(&control_progress);
        }
        if (!audio_done) {
            audio_done = k_sem_take(&stream_ended, K_MSEC(AUDIO_STOP_TIMEOUT_MS)) == 0;
        }
        (void)pilot_stream_inhibit();
        if (audio_done) {
            /* The worker no longer owns the samples, even if another subsystem stalls. */
            access_forget(recording, sizeof(recording));
        }
        bool analysis_done = k_sem_take(&estimator_ended, K_MSEC(300)) == 0;
        mark_progress(&control_progress);
        bool radio_done = !communication_started ||
                          communication_waitForWiFiStop(K_MSEC(1500)) == 0;
        if (communication_started && radio_done) {
            /* The listening acknowledgement permits a retained station. USB can keep it alive. */
            mark_progress(&control_progress);
            pilot_radio_shutdown();
            uint32_t start = k_uptime_get_32();
            while (!pilot_radio_stopped() && k_uptime_get_32() - start < 1500U &&
                   !atomic_get(&cutoff)) {
                k_msleep(5);
            }
            radio_done = pilot_radio_stopped();
        }
        finished = audio_done && analysis_done && radio_done;
    }
    bool display_done = k_sem_take(&display_ended, K_MSEC(400)) == 0;
    mark_progress(&control_progress);
    if (finished && display_done && running && !atomic_get(&cutoff)) {
        if (storage_ready && instrument.mode == PILOT_POWER_DOWN && !instrument.warning) {
            uint8_t preferences[3];
            pilot_preferences(&instrument, &controls, preferences);
            if (memcmp(saved_preferences, preferences, sizeof(preferences)) != 0) {
                (void)storage_write("pilot/ui", preferences, sizeof(preferences));
            }
        }
        access_forget(&instrument, sizeof(instrument));
        access_forget(&schedule, sizeof(schedule));
    }
    if (display_done) {
        board_clear_frames();
    }
    access_clear();
    (void)pilot_stream_inhibit();
    board_power_down();
    if (!finished || !display_done || atomic_get(&cutoff)) {
        /* USB may sustain VSYS. A reset also disarms any blocked bus driver. */
        sys_reboot(SYS_REBOOT_COLD);
    }
    k_thread_abort(supervisor_thread);
    (void)wdt_disable(watchdog);
    wait_for_start();
}

static bool wait_for_release(void)
{
    struct power_key key = {0};
    bool lit = false;
    for (;;) {
        int level = board_key();
        mark_progress(&control_progress);
        if (level < 0 || atomic_get(&panel_ready) < 0 || atomic_get(&cutoff)) {
            return false;
        }
        enum power_key_result result = pilot_power_key_sample(&key, level == 1, k_uptime_get_32());
        atomic_set(&boot_progress, (atomic_val_t)key.progress);
        if (result == POWER_KEY_CANCEL) {
            return false;
        }
        if (result == POWER_KEY_READY && !lit) {
            if (board_set_light(true)) {
                return false;
            }
            lit = true;
        }
        if (result == POWER_KEY_ACCEPT) {
            (void)board_set_light(false);
            return atomic_get(&panel_ready) == 1;
        }
        k_msleep(2);
    }
}

int main(void)
{
    if (board_start() != 0 || board_key() != 1 || start_watchdog() != 0) {
        (void)pilot_stream_inhibit();
        board_power_down();
        wait_for_start();
        return 0;
    }
    mark_progress(&panel_progress);
    mark_progress(&control_progress);
    k_thread_priority_set(k_current_get(), 5);
    k_thread_start(supervisor_thread);
    k_thread_start(display_thread);
    if (!wait_for_release()) {
        stop_instrument(false);
        return 0;
    }
    uint32_t started = k_uptime_get_32();
    pilot_init(&instrument, recording, clips, started);
    instrument.incremental_erasure = true;
    storage_ready = storage_init() == 0;
    if (storage_ready && storage_read("pilot/ui", saved_preferences, sizeof(saved_preferences))) {
        memset(saved_preferences, 0, sizeof(saved_preferences));
    }
    pilot_restore(&instrument, &controls, saved_preferences);
    k_thread_start(estimator_thread);
    k_thread_start(audio_thread);
    atomic_set(&operating, 1);
    uint32_t fault_since = 0;
    bool faulted = false;
    bool old_light = false;
    uint32_t identity = instrument.identity;
    for (;;) {
        int result = board_sample_inputs(&sample, k_uptime_get_32());
        mark_progress(&control_progress);
        lock_state();
        uint32_t now = k_uptime_get_32();
        if (result != 0 || atomic_get(&panel_ready) != 1 || atomic_get(&cutoff)) {
            pilot_fault(&instrument, "Input fault");
            sample.key = board_key() == 1;
            sample.detents = 0;
        }
        bool wireless = communication_started && atomic_get(&radio_connected) &&
                        !atomic_get(&radio_broken) && wifi_isConnected();
        instrument.server_unavailable = !communication_started ||
                                        access_state_get() != ACCESS_READY;
        bool end_signal = pilot_apply_inputs(&instrument, &controls, &sample, wireless, now);
        service_hardware();
        pilot_erase_step(&instrument, 512U);
        enum pilot_mode mode = instrument.mode;
        bool warning = instrument.warning;
        bool recording_active = pilot_recording_active(&instrument);
        bool identity_changed = identity != instrument.identity;
        identity = instrument.identity;
        if (end_signal || identity_changed) {
            notify_estimator();
        }
        unlock_state();
        if (mode == PILOT_FAULT && !faulted) {
            timing_failed();
            faulted = true;
            fault_since = now;
            (void)pilot_stream_inhibit();
        }
        if (mode == PILOT_POWER_DOWN || atomic_get(&cutoff) ||
            (faulted && now - fault_since >= 8000U)) {
            stop_instrument(true);
            return 0;
        }
        bool illuminate = recording_active || ((faulted || warning) && now % 1000U < 500U);
        if (illuminate != old_light) {
            if (board_set_light(illuminate)) {
                report_fault("Light fault");
            }
            old_light = illuminate;
        }
        k_msleep(2);
    }
}
