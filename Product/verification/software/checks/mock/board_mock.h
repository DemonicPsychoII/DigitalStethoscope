#ifndef PILOT_PIN_STUBS_H
#define PILOT_PIN_STUBS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(condition) do { if (!(condition)) { fprintf(stderr, "%s:%d: %s\n", \
    __FILE__, __LINE__, #condition); exit(1); } } while (0)
#define __aligned(amount) __attribute__((aligned(amount)))
#define GPIO_INPUT 1
#define GPIO_OUTPUT_LOW 2
#define GPIO_OUTPUT_INACTIVE 8
#define GPIO_OPEN_DRAIN 16
#define GPIO_OUTPUT_ACTIVE 4
#define K_MUTEX_DEFINE(name) static int name
#define K_MSEC(value) (value)
#define ARRAY_SIZE(array) (sizeof(array)/sizeof((array)[0]))
#define BUILD_ASSERT(condition, text) _Static_assert(condition, text)
#define BIT(pin) (1U << (pin))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define SYS_INIT(name, level, priority)
#define DT_PATH(name) name
#define DT_REG_ADDR(node) 0x60004000
#define DT_NODELABEL(name) fake_##name
#define DT_CHOSEN(name) fake_display
#define DEVICE_DT_GET(node) (&node)
#define GPIO_DT_SPEC_GET(node, name) spec_##name
#define GPIO_DT_SPEC_GET_BY_IDX(node, name, index) spec_##name##_##index
#define PWM_DT_SPEC_GET(node) {.period = 40000U}

struct device { int bus; };
static const struct device fake_pilot_expander = {0};
static const struct device fake_i2c0 = {1};
static const struct device fake_display = {2};
static const struct device native = {3};
struct gpio_dt_spec { const struct device *port; unsigned pin; bool inverted; };
struct pwm_dt_spec { uint32_t period; };
struct display_buffer_descriptor { unsigned width, height, pitch, buf_size; };
typedef uint32_t gpio_port_value_t;

#define DT_FOREACH_PROP_ELEM_SEP(node, property, operation, separator) \
    {&native, 4, false}, {&native, 5, false}, {&native, 8, false}, \
    {&native, 40, false}, {&native, 41, false}, {&native, 42, false}
#define spec_pilot_dac_reset_gpios {&native, 45, true}
#define spec_power_hold_gpios {&native, 46, false}
#define spec_key_gpios {&native, 3, true}
#define spec_key_light_gpios {&native, 17, false}
#define spec_panel_select_gpios {&fake_pilot_expander, 7, true}
#define spec_reset_gpios {&fake_pilot_expander, 6, true}
#define spec_encoder_gpios_0 {&native, 7, true}
#define spec_encoder_gpios_1 {&native, 39, true}
#define spec_encoder_gpios_2 {&native, 1, true}
#define spec_encoder_gpios_3 {&native, 2, true}
#define spec_switch_gpios_0 {&native, 18, true}
#define spec_switch_gpios_1 {&native, 21, true}

struct pin {
    bool output;
    bool high;
    bool configured;
    bool open_drain;
    bool sinking;
};

enum selector_operation {
    CONFIGURE_PROBE, ASSERT_PROBE, RELEASE_PROBE, SAMPLE_RAW, SAMPLE_MURMUR, SAMPLE_PORT
};
static int (*selector_callback)(enum selector_operation operation);
static unsigned settle_calls;
static void k_busy_wait(unsigned microseconds)
{
    CHECK(microseconds == 10U);
    ++settle_calls;
}
static struct pin lines[4][49];
static bool busy, lock_held, started, fail_expander, fail_gauge, reset_stuck;
static unsigned power, writes, fail_write, polls, resets, release, frames, elapsed, soc, millivolts;
static int k_mutex_lock(int *lock, int timeout)
{
    CHECK(timeout == 4 && !*lock && !lock_held);
    if (busy) { return -EBUSY; }
    *lock = 1;
    lock_held = true;
    return 0;
}
static int k_mutex_unlock(int *lock)
{
    CHECK(*lock && lock_held);
    *lock = 0;
    lock_held = false;
    return 0;
}
static void (*on_sleep)(unsigned time);
static void k_msleep(unsigned duration)
{
    elapsed += duration;
    if (on_sleep) { on_sleep(elapsed); }
}
static uint32_t k_uptime_get_32(void) { return elapsed; }
static bool device_is_ready(const struct device *hardware)
{
    return hardware != &fake_display || started;
}
static bool gpio_is_ready_dt(const struct gpio_dt_spec *pin) { return device_is_ready(pin->port); }
static int gpio_pin_configure(const struct device *port, unsigned pin, int flags)
{
    struct pin *line = &lines[port->bus][pin];
    if ((port == &native && pin == 18U) || (port == &fake_pilot_expander && pin == 0U)) {
        CHECK(flags == GPIO_INPUT);
    }
    if (port == &native && pin == 21U) {
        CHECK(flags == (GPIO_INPUT | GPIO_OPEN_DRAIN | GPIO_OUTPUT_INACTIVE));
        if (selector_callback && selector_callback(CONFIGURE_PROBE)) { return -EIO; }
        if (!line->configured) { line->high = true; }
        line->open_drain = true;
        line->sinking = false;
    }
    line->configured = true;
    line->output = flags != GPIO_INPUT;
    if (flags == GPIO_OUTPUT_LOW) { line->high = false; }
    return 0;
}
static int gpio_pin_set_dt(const struct gpio_dt_spec *pin, int value)
{
    struct pin *line = &lines[pin->port->bus][pin->pin];
    CHECK(line->configured && line->output);
    if (line->open_drain) {
        CHECK(pin->inverted && pin->port == &native && pin->pin == 21U && lock_held);
        if (selector_callback && selector_callback(value ? ASSERT_PROBE : RELEASE_PROBE)) {
            return -EIO;
        }
        line->sinking = value != 0;
        return 0;
    }
    line->high = !!value != pin->inverted;
    if (pin->port == &fake_pilot_expander && pin->pin == 6) {
        if (line->high) {
            CHECK(resets && elapsed >= 20U);
            ++release;
        } else {
            ++resets;
        }
    }
    return 0;
}
static int gpio_pin_configure_dt(const struct gpio_dt_spec *pin, int flags)
{
    if (gpio_pin_configure(pin->port, pin->pin, flags)) { return -EIO; }
    if (flags == GPIO_OUTPUT_ACTIVE || flags == GPIO_OUTPUT_INACTIVE) {
        return gpio_pin_set_dt(pin, flags == GPIO_OUTPUT_ACTIVE);
    }
    return 0;
}
static int gpio_pin_get_dt(const struct gpio_dt_spec *pin)
{
    struct pin *line = &lines[pin->port->bus][pin->pin];
    CHECK(line->configured && (!line->output || line->open_drain));
    if (selector_callback && pin->port == &native && (pin->pin == 18U || pin->pin == 21U) &&
        selector_callback(pin->pin == 18U ? SAMPLE_RAW : SAMPLE_MURMUR)) {
        return -EIO;
    }
    return (line->high && !line->sinking) != pin->inverted;
}
static int gpio_port_get_raw(const struct device *chip, uint32_t *values)
{
    CHECK(chip == &fake_pilot_expander);
    if (started && polls >= 2U) { CHECK(lock_held); }
    ++polls;
    if (fail_expander || (selector_callback && selector_callback(SAMPLE_PORT))) { return -EIO; }
    *values = 0;
    for (unsigned pin = 0; pin < 16; ++pin) {
        struct pin *line = &lines[chip->bus][pin];
        CHECK(line->configured);
        if (line->high || (pin == 6U && reset_stuck)) { *values |= BIT(pin); }
    }
    return 0;
}
static int device_init(const struct device *hardware)
{
    CHECK(hardware == &fake_display && resets && release && elapsed >= 140U);
    CHECK(lines[0][6].output && lines[0][6].high && lines[0][7].output && !lines[0][7].high);
    started = true;
    return 0;
}
static unsigned expected_writes = 30U;
static int display_blanking_off(const struct device *hardware)
{
    CHECK(device_is_ready(hardware) && writes == expected_writes);
    return 0;
}
static void (*on_display_write)(unsigned x, unsigned y,
                                const struct display_buffer_descriptor *desc, const void *data);

static int display_write(const struct device *hardware, unsigned x, unsigned y,
                         const struct display_buffer_descriptor *desc, const void *data)
{
    CHECK(device_is_ready(hardware) && data && !lock_held);
    CHECK(desc->width == desc->pitch && desc->buf_size == desc->width * desc->height * 2U);
    CHECK(desc->buf_size <= 4092U && x + desc->width <= 240U && y + desc->height <= 240U);
    ++writes;
    if (y == 0) { ++frames; }
    if (writes == fail_write) { return -EIO; }
    if (on_display_write) { on_display_write(x, y, desc, data); }
    return 0;
}
static bool pwm_is_ready_dt(const struct pwm_dt_spec *pwm) { return pwm->period != 0; }
static int pwm_set_pulse_dt(const struct pwm_dt_spec *pwm, unsigned pulse)
{
    CHECK(pwm->period == 40000U);
    power = pulse;
    return 0;
}
static int i2c_burst_read(const struct device *hardware, unsigned address, unsigned reg,
                          uint8_t *bytes, size_t count)
{
    CHECK(hardware == &fake_i2c0 && address == 0x36 && count == 2 && lock_held);
    if (fail_gauge) { return -ENXIO; }
    CHECK(reg == 4U || reg == 2U);
    unsigned value = reg == 4U ? soc << 8 : millivolts * 64U / 5U;
    bytes[0] = (uint8_t)(value >> 8);
    bytes[1] = (uint8_t)value;
    return 0;
}
static uint16_t sys_get_be16(const uint8_t *bytes) { return (uint16_t)((bytes[0] << 8U) | bytes[1]); }
#endif
