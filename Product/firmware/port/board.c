#include "board.h"
#include "access.h"
#include "metrics.h"
#include "bus.h"
#include "encoder.h"
#include "panel.h"

#include <errno.h>
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/display.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>

#define BOARD DT_PATH(zephyr_user)
BUILD_ASSERT(DT_REG_ADDR(DT_NODELABEL(gpio0)) == DT_REG_ADDR(DT_NODELABEL(gpio1)),
             "ESP32-S3 GPIO bank offsets are already in gpio_dev_t");

#define SELECTOR_PROBE_MODE (GPIO_INPUT | GPIO_OUTPUT_INACTIVE | GPIO_OPEN_DRAIN)
#define SELECTOR_SETTLE_US 10U
#define SELECTOR_RAW BIT(0)
#define SELECTOR_MURMUR BIT(1)
#define SELECTOR_BPM BIT(2)

#define GAUGE_ADDRESS 0x36U
#define GAUGE_STATE_OF_CHARGE 0x04U
#define GAUGE_CELL_VOLTAGE 0x02U

static const struct gpio_dt_spec latch = GPIO_DT_SPEC_GET(BOARD, power_hold_gpios);
static const struct gpio_dt_spec key = GPIO_DT_SPEC_GET(BOARD, key_gpios);
static const struct gpio_dt_spec indicator = GPIO_DT_SPEC_GET(BOARD, key_light_gpios);
static const struct pwm_dt_spec light = PWM_DT_SPEC_GET(BOARD);
static const struct gpio_dt_spec reset_panel = GPIO_DT_SPEC_GET(DT_PATH(pilot_mipi), reset_gpios);
static const struct gpio_dt_spec select_panel = GPIO_DT_SPEC_GET(BOARD, panel_select_gpios);
static const struct gpio_dt_spec wheels[] = {
    GPIO_DT_SPEC_GET_BY_IDX(BOARD, encoder_gpios, 0),
    GPIO_DT_SPEC_GET_BY_IDX(BOARD, encoder_gpios, 1),
    GPIO_DT_SPEC_GET_BY_IDX(BOARD, encoder_gpios, 2),
    GPIO_DT_SPEC_GET_BY_IDX(BOARD, encoder_gpios, 3)
};
static const struct gpio_dt_spec selector[] = {
    GPIO_DT_SPEC_GET_BY_IDX(BOARD, switch_gpios, 0),
    GPIO_DT_SPEC_GET_BY_IDX(BOARD, switch_gpios, 1)
};
static const struct device *const expander = DEVICE_DT_GET(DT_NODELABEL(pilot_expander));
static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct device *const panel = DEVICE_DT_GET(DT_CHOSEN(zephyr_display));
static struct pilot_encoder encoders[2];
static bool hold_ready;
static uint16_t logical[2][PANEL_PIXELS] __attribute__((section(".ext_ram.bss"), aligned(4)));
static uint16_t transformed[PANEL_PIXELS] __attribute__((section(".ext_ram.bss"), aligned(4)));
static struct panel_plan window_plan __attribute__((section(".ext_ram.bss"), aligned(4)));
static uint8_t strip[PANEL_TRANSFER_CAPACITY] __aligned(4);
static unsigned next_buffer;
static bool previous_valid;

struct display_frame {
    enum pilot_screen screen;
    unsigned visible_time, progress, volume, battery, confidence, bpm_tenths, filter, menu, demo;
    bool wifi, connected, charging, rotated, has_notice;
    int8_t waveform[sizeof(((struct pilot_display *)0)->waveform)];
    char notice[32];
};

static struct display_frame last_frame;
static bool last_frame_valid;
static struct pilot_live_layout previous_live_layout;
static bool live_buffers_ready;
K_MUTEX_DEFINE(bus_lock);

int board_bus_take(void)
{
    /* ESP32 waits for bus idle before taking its own semaphore. Serialize earlier. */
    return k_mutex_lock(&bus_lock, K_MSEC(4));
}

void board_bus_release(void)
{
    (void)k_mutex_unlock(&bus_lock);
}

static int hold_power(void)
{
    if (!gpio_is_ready_dt(&latch)) {
        return -ENODEV;
    }
    int result = gpio_pin_configure_dt(&latch, GPIO_OUTPUT_ACTIVE);
    hold_ready = result == 0;
    return result;
}

/* The strap is sampled before GPIO initialization. Sustain VSYS during panel and network setup. */
SYS_INIT(hold_power, POST_KERNEL, 44);

int board_key(void)
{
    return gpio_pin_get_dt(&key);
}

int board_set_light(bool on)
{
    return gpio_pin_set_dt(&indicator, on);
}

int board_set_brightness(unsigned duty_percent)
{
    if (!pwm_is_ready_dt(&light) || duty_percent > 100U) {
        return -EINVAL;
    }
    return pwm_set_pulse_dt(&light, (light.period * duty_percent) / 100U);
}

int board_start(void)
{
    if (!hold_ready || !device_is_ready(expander) || !device_is_ready(bus)) {
        return -ENODEV;
    }
    if (gpio_pin_configure_dt(&key, GPIO_INPUT) ||
        gpio_pin_configure_dt(&indicator, GPIO_OUTPUT_INACTIVE) ||
        board_set_brightness(0)) {
        return -EIO;
    }
    for (unsigned index = 0; index < ARRAY_SIZE(wheels); ++index) {
        if (gpio_pin_configure_dt(&wheels[index], GPIO_INPUT)) {
            return -EIO;
        }
    }
    /* The centre contact can ground GPIO21 at any time, including during a probe. */
    if (gpio_pin_configure_dt(&selector[0], GPIO_INPUT) ||
        gpio_pin_configure_dt(&selector[1], SELECTOR_PROBE_MODE)) {
        return -EIO;
    }
    for (unsigned pin = 0; pin < 6U; ++pin) {
        if (gpio_pin_configure(expander, pin, GPIO_INPUT)) {
            return -EIO;
        }
    }
    /* Hold the unconnected P10 through P17 low instead of leaving their CMOS inputs floating. */
    for (unsigned pin = 8; pin < 16U; ++pin) {
        if (gpio_pin_configure(expander, pin, GPIO_OUTPUT_LOW)) {
            return -EIO;
        }
    }
    /* SPI2 is dedicated to this panel. P07 cannot be toggled from an SPI interrupt. */
    if (gpio_pin_configure_dt(&select_panel, GPIO_OUTPUT_ACTIVE)) {
        return -EIO;
    }
    return 0;
}

int board_initializePanel(void)
{
    previous_valid = false;
    /* Verify an explicit reset as the generic controller ignores the reset return code. */
    if (gpio_pin_configure_dt(&reset_panel, GPIO_OUTPUT_ACTIVE) != 0) {
        return -EIO;
    }
    k_msleep(20);
    gpio_port_value_t pins;
    if (gpio_port_get_raw(expander, &pins) || (pins & (BIT(6) | BIT(7))) ||
        gpio_pin_set_dt(&reset_panel, 0) != 0) {
        return -EIO;
    }
    k_msleep(120);
    int result = device_init(panel);
    if (result != 0 || !device_is_ready(panel)) {
        return -ENODEV;
    }
    if (gpio_port_get_raw(expander, &pins) || (pins & (BIT(6) | BIT(7))) != BIT(6)) {
        return -EIO;
    }
    return 0;
}

int board_panel_start(void)
{
    int result = board_initializePanel();
    if (result != 0) {
        return result;
    }
    struct pilot_display splash = {.screen = SCREEN_STARTUP, .notice = "Starting"};
    if (board_render(&splash) || display_blanking_off(panel)) {
        return -EIO;
    }
    return 0;
}

static int read_battery(struct board_sample *sample)
{
    uint8_t bytes[2];
    int result = i2c_burst_read(bus, GAUGE_ADDRESS, GAUGE_STATE_OF_CHARGE, bytes, sizeof(bytes));
    if (result != 0) {
        return result;
    }
    unsigned percent = MIN(100U, (unsigned)bytes[0]);
    result = i2c_burst_read(bus, GAUGE_ADDRESS, GAUGE_CELL_VOLTAGE, bytes, sizeof(bytes));
    if (result != 0) {
        return result;
    }
    /* MAX17048 VCELL has 78.125 microvolts per count. */
    unsigned millivolts = (sys_get_be16(bytes) * 5U) / 64U;
    sample->batteryMillivolts = millivolts;
    sample->battery_percent = percent;
    sample->battery_warning = (percent <= 5U || millivolts < 3300U);
    return 0;
}

static int selector_contacts(gpio_port_value_t *ports)
{
    int raw = gpio_pin_get_dt(&selector[0]);
    int murmur = gpio_pin_get_dt(&selector[1]);
    if (raw < 0 || murmur < 0 || gpio_port_get_raw(expander, ports) != 0) {
        return -EIO;
    }
    return (raw ? SELECTOR_RAW : 0U) | (murmur ? SELECTOR_MURMUR : 0U) |
           ((*ports & BIT(0)) ? 0U : SELECTOR_BPM);
}

static int probe_selector(void)
{
    /* A half-turn connects an outer contact to GPIO21 in place of ground. */
    gpio_port_value_t probe_ports;
    int driven = gpio_pin_set_dt(&selector[1], 1);
    if (driven == 0) {
        k_busy_wait(SELECTOR_SETTLE_US);
        driven = selector_contacts(&probe_ports);
    }
    if (gpio_pin_set_dt(&selector[1], 0) != 0) {
        (void)gpio_pin_configure_dt(&selector[1], SELECTOR_PROBE_MODE);
        return -EIO;
    }
    if (driven < 0 || !(driven & SELECTOR_MURMUR)) {
        return -EIO;
    }

    /* A contact that stays low after release may have moved during the read. */
    k_busy_wait(SELECTOR_SETTLE_US);
    int released = selector_contacts(&probe_ports);
    if (released < 0) {
        return -EIO;
    }
    return released == 0 ? (driven & (SELECTOR_RAW | SELECTOR_BPM)) : 0;
}

int board_sample_inputs(struct board_sample *sample, uint32_t now)
{
    static bool first = true;
    static uint32_t last_gauge;
    static uint32_t last_switch;
    static gpio_port_value_t ports;
    int button = board_key();
    if (button < 0) {
        return button;
    }
    sample->key = button != 0;
    for (unsigned index = 0; index < 2; ++index) {
        int first_phase = gpio_pin_get_dt(&wheels[index * 2U]);
        int second_phase = gpio_pin_get_dt(&wheels[index * 2U + 1U]);
        if (first_phase < 0 || second_phase < 0) {
            return -EIO;
        }
        int detent = pilot_encoder_sample(&encoders[index], first_phase != 0, second_phase != 0);
        if (index == 0) {
            sample->leftDetents = detent;
        } else {
            sample->rightDetents = -detent;
        }
    }
    sample->detents = sample->leftDetents + sample->rightDetents;
    if (first || (now - last_switch) >= 10U) {
        if (board_bus_take() != 0) {
            return -EIO;
        }
        int contacts = selector_contacts(&ports);
        if (contacts == 0) {
            contacts = probe_selector();
        }
        board_bus_release();
        if (contacts < 0) {
            return -EIO;
        }
        switch (contacts) {
        case SELECTOR_RAW:
            sample->selected_filter = AUDIO_LISTENING_PATH_RAW;
            break;
        case SELECTOR_MURMUR:
            sample->selected_filter = AUDIO_LISTENING_PATH_MURMUR;
            break;
        case SELECTOR_BPM:
            sample->selected_filter = AUDIO_LISTENING_PATH_BPM;
            break;
        default:
            sample->selected_filter = -1;
        }
        sample->expanderInputs = (uint8_t)(ports & 0x3fU);
        sample->external_power = (ports & BIT(5)) != 0U;
        sample->charge_fault = sample->external_power && !(ports & BIT(3));
        sample->charging = sample->external_power && !sample->charge_fault && !(ports & BIT(4));
        sample->jack = (ports & BIT(1)) != 0U;
        last_switch = now;
    }
    if (first || (now - last_gauge) >= 1000U) {
        if (board_bus_take() != 0) {
            return -EBUSY;
        }
        int result = read_battery(sample);
        board_bus_release();
        sample->batteryAvailable = (result == 0);
        if (result != 0 && !sample->external_power) {
            return result;
        }
        if (result != 0) {
            sample->batteryMillivolts = 0;
            sample->battery_percent = 0;
            sample->battery_warning = true;
        }
        last_gauge = now;
    }
    first = false;
    return 0;
}

/* Match the blink, timer labels and finish prompt in pilot_render. */
static unsigned display_visible_time(const struct pilot_display *state)
{
    switch (state->screen) {
    case SCREEN_ACQUIRING: return (state->milliseconds % 1000U) >= 500U;
    case SCREEN_RECORD: return MIN(state->elapsed, 10000U) / 100U;
    case SCREEN_HOLD: return MIN(state->elapsed, 5000U) / 1000U;
    case SCREEN_LIVE: return state->elapsed >= 15000U;
    default: return 0;
    }
}

static unsigned display_visible_progress(const struct pilot_display *state)
{
    switch (state->screen) {
    case SCREEN_RECORD:
    case SCREEN_REPLAY:
    case SCREEN_DEMO:
    case SCREEN_HOLD:
    case SCREEN_STARTUP:
        return state->progress;
    default:
        return 0;
    }
}

static bool display_shows_waveform(enum pilot_screen screen)
{
    return (unsigned)screen <= SCREEN_SENDING && screen != SCREEN_MENU;
}

static bool display_frame_matches(const struct pilot_display *state, unsigned visible_time, unsigned progress)
{
    return last_frame.screen == state->screen &&
           last_frame.visible_time == visible_time && last_frame.progress == progress &&
           last_frame.volume == state->volume && last_frame.battery == state->battery &&
           last_frame.confidence == state->confidence && last_frame.bpm_tenths == state->bpm_tenths &&
           last_frame.filter == state->filter && last_frame.menu == state->menu && last_frame.demo == state->demo &&
           last_frame.wifi == state->wifi && last_frame.connected == state->connected &&
           last_frame.charging == state->charging && last_frame.rotated == state->rotated &&
           last_frame.has_notice == (state->notice != NULL) &&
           (!last_frame.has_notice || strcmp(last_frame.notice, state->notice) == 0) &&
           (!display_shows_waveform(state->screen) ||
            memcmp(last_frame.waveform, state->waveform, sizeof(last_frame.waveform)) == 0);
}

static bool display_remember_frame(const struct pilot_display *state, unsigned visible_time, unsigned progress)
{
    /* A setup notice can contain the temporary key. Render it without retaining a snapshot. */
    if (state->screen == SCREEN_WIFI_SETUP || (unsigned)state->screen > SCREEN_STARTUP) {
        return false;
    }
    if (state->notice != NULL) {
        size_t length = 0;
        while (length < sizeof(last_frame.notice) && state->notice[length] != '\0') {
            ++length;
        }
        if (length == sizeof(last_frame.notice)) {
            return false;
        }
        memcpy(last_frame.notice, state->notice, length + 1U);
    }
    last_frame.screen = state->screen;
    last_frame.visible_time = visible_time;
    last_frame.progress = progress;
    last_frame.volume = state->volume;
    last_frame.battery = state->battery;
    last_frame.confidence = state->confidence;
    last_frame.bpm_tenths = state->bpm_tenths;
    last_frame.filter = state->filter;
    last_frame.menu = state->menu;
    last_frame.demo = state->demo;
    last_frame.wifi = state->wifi;
    last_frame.connected = state->connected;
    last_frame.charging = state->charging;
    last_frame.rotated = state->rotated;
    last_frame.has_notice = state->notice != NULL;
    if (display_shows_waveform(state->screen)) {
        memcpy(last_frame.waveform, state->waveform, sizeof(last_frame.waveform));
    }
    return true;
}

int board_render(const struct pilot_display *state)
{
    uint32_t start = k_uptime_get_32();
    unsigned visible_time = display_visible_time(state);
    unsigned progress = display_visible_progress(state);
    if (previous_valid && last_frame_valid && display_frame_matches(state, visible_time, progress)) {
        timing_display_frame(k_uptime_get_32() - start, 0);
        return 0;
    }

    unsigned bytes = 0;
    uint16_t *current = logical[next_buffer];
    const uint16_t *previous = previous_valid ? logical[1U - next_buffer] : NULL;
    struct pilot_live_layout layout;
    const bool matching_live_layout = pilot_live_layout_matches(state, &previous_live_layout, &layout) && previous != NULL;
    if (matching_live_layout && live_buffers_ready) {
        pilot_render_live_waveform(state, current);
    } else {
        pilot_render(state, current);
    }
    if (matching_live_layout) {
        pilot_rotate_live_waveform(current, previous, transformed, 40, state->rotated, &window_plan);
    } else {
        pilot_rotate_changed(current, previous, transformed, 40, &window_plan);
    }
    for (unsigned band = 0; band < PANEL_BANDS; ++band) {
        struct panel_slice slice;
        while (panel_encode_window(transformed, &window_plan, band, strip, &slice)) {
            const struct display_buffer_descriptor descriptor = {
                .width = slice.width,
                .height = slice.height,
                .pitch = slice.width,
                .buf_size = slice.length,
            };
            int result = display_write(panel, slice.x, slice.y, &descriptor, strip);
            bytes += PANEL_WINDOW_COMMAND_BYTES + slice.length;
            if (result != 0) {
                previous_valid = false;
                return result;
            }
        }
    }
    last_frame_valid = display_remember_frame(state, visible_time, progress);
    timing_display_frame(k_uptime_get_32() - start, bytes);
    previous_live_layout = layout;
    /* Two successful frames with the same layout seed both logical buffers. */
    live_buffers_ready = matching_live_layout;
    previous_valid = true;
    next_buffer = 1U - next_buffer;
    return 0;
}

void board_clear_frames(void)
{
    access_forget(logical, sizeof(logical));
    access_forget(transformed, sizeof(transformed));
    access_forget(&window_plan, sizeof(window_plan));
    access_forget(strip, sizeof(strip));
    access_forget(&last_frame, sizeof(last_frame));
    last_frame_valid = false;
    access_forget(&previous_live_layout, sizeof(previous_live_layout));
    live_buffers_ready = false;
    previous_valid = false;
}

void board_release_power(void)
{
    if (hold_ready) {
        (void)gpio_pin_set_dt(&latch, 0);
    }
}

void board_power_down(void)
{
    /* No SPI or I2C dependency on the path that releases the power latch. */
    board_release_power();
    (void)board_set_light(false);
    (void)board_set_brightness(0);
}
