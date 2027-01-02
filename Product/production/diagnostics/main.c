#include "board.h"
#include "panel.h"

#include <errno.h>
#include <zephyr/drivers/display.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/logging/log_ctrl.h>

#if defined(CONFIG_NETWORKING) || defined(CONFIG_SETTINGS) || defined(CONFIG_I2S) || defined(CONFIG_SHELL)
#error "Factory diagnostics require an offline, muted build without settings or shell access"
#endif

#define DIAGNOSTICS_INTERVAL_MS 250U
#define DIAGNOSTICS_DURATION_MS 60000U
#define DIAGNOSTICS_RELEASE_MS 7000U

static const struct gpio_dt_spec diagnostics_Reset = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), pilot_dac_reset_gpios);
static const struct gpio_dt_spec diagnostics_IdlePins[] = {
    DT_FOREACH_PROP_ELEM_SEP(DT_PATH(zephyr_user), pilot_i2s_idle_gpios, GPIO_DT_SPEC_GET_BY_IDX, (,))
};
BUILD_ASSERT(ARRAY_SIZE(diagnostics_IdlePins) == 6U, "All six audio outputs must idle low");
static const struct device *const diagnostics_Panel = DEVICE_DT_GET(DT_CHOSEN(zephyr_display));

static int diagnostics_mute(void)
{
    const bool ready = gpio_is_ready_dt(&diagnostics_Reset);
    int result = ready ? gpio_pin_configure_dt(&diagnostics_Reset, GPIO_OUTPUT_ACTIVE) : -ENODEV;

    for(size_t index = 0U; index < ARRAY_SIZE(diagnostics_IdlePins); ++index)
    {
        const struct gpio_dt_spec *pin = &diagnostics_IdlePins[index];
        const bool available = gpio_is_ready_dt(pin);
        const int error = available ? gpio_pin_configure_dt(pin, GPIO_OUTPUT_LOW) : -ENODEV;

        if(result == 0)
        {
            result = error;
        }
    }

    return result;
}

static int diagnostics_drawPattern(void)
{
    static const uint16_t colors[] = {0xf800U, 0x07e0U, 0x001fU};
    uint8_t line[2U * PANEL_WIDTH];
    const struct display_buffer_descriptor descriptor = {
        .width = PANEL_WIDTH,
        .height = 1U,
        .pitch = PANEL_WIDTH,
        .buf_size = sizeof(line),
    };
    int result = board_initializePanel();

    for(unsigned column = 0U; column < PANEL_WIDTH; ++column)
    {
        const uint16_t color = colors[column / (PANEL_WIDTH / 3U)];

        line[2U * column] = (uint8_t)(color >> 8U);
        line[2U * column + 1U] = (uint8_t)(color & 0xffU);
    }

    for(uint16_t row = 0U; (row < PANEL_WIDTH) && (result == 0); ++row)
    {
        result = display_write(diagnostics_Panel, 0U, row, &descriptor, line);
    }

    if(result == 0)
    {
        result = display_blanking_off(diagnostics_Panel);
    }

    if(result == 0)
    {
        result = board_set_brightness(20U);
    }

    return result;
}

static int diagnostics_observe(void)
{
    struct board_sample sample = {0};
    const uint32_t start = k_uptime_get_32();
    uint32_t lastReport = (start - DIAGNOSTICS_INTERVAL_MS);
    uint32_t elapsed = 0U;
    unsigned leftUp = 0U;
    unsigned leftDown = 0U;
    unsigned rightUp = 0U;
    unsigned rightDown = 0U;
    unsigned filters = 0U;
    unsigned jackStates = 0U;
    unsigned keyStates = 0U;
    unsigned gaps = 0U;
    struct pilot_contact selector = {0};
    struct pilot_contact jack = {0};
    struct pilot_contact key = {0};
    int result = 0;
    bool released = false;
    bool stop = false;

    while((result == 0) && !stop && (elapsed < DIAGNOSTICS_DURATION_MS))
    {
        const uint32_t now = k_uptime_get_32();
        const uint32_t sinceReport = (now - lastReport);

        elapsed = (now - start);
        result = board_sample_inputs(&sample, now);

        if(result == 0)
        {
            leftUp += (sample.leftDetents > 0) ? 1U : 0U;
            leftDown += (sample.leftDetents < 0) ? 1U : 0U;
            rightUp += (sample.rightDetents > 0) ? 1U : 0U;
            rightDown += (sample.rightDetents < 0) ? 1U : 0U;
            const bool jackChanged = pilot_debounce(&jack, sample.jack, now, 100U);
            const bool keyChanged = pilot_debounce(&key, sample.key, now, 30U);
            const bool selectorChanged = pilot_debounce(&selector, sample.selected_filter, now, 30U);
            const uint32_t stableMs = (now - selector.since);

            if(jackChanged)
            {
                jackStates |= sample.jack ? 2U : 1U;
            }

            if(keyChanged)
            {
                keyStates |= sample.key ? 2U : 1U;
                stop = (released && sample.key);
                released = (released || !sample.key);
                result = board_set_light(sample.key);
            }

            if(sample.selected_filter < 0)
            {
                ++gaps;

                if(stableMs >= 1000U)
                {
                    result = -EINVAL;
                }
            }

            if(selectorChanged && (sample.selected_filter >= 0))
            {
                filters |= (1U << (unsigned)sample.selected_filter);
            }

            if(sample.charge_fault || sample.charging || (!sample.external_power && sample.battery_warning))
            {
                result = -EIO;
            }
            else if(!released && (elapsed >= DIAGNOSTICS_RELEASE_MS))
            {
                result = -ETIMEDOUT;
            }
            else
            {
                /* Keep the selector or indicator error. */
            }

            if((sinceReport >= DIAGNOSTICS_INTERVAL_MS) || (result != 0) || stop)
            {
                printk("B117D INPUT ms=%u key=%u filter=%d port=%02x jack=%u usb=%u gauge=%u mV=%u percent=%u\n",
                       elapsed, (unsigned)sample.key, sample.selected_filter, (unsigned)sample.expanderInputs,
                       (unsigned)sample.jack, (unsigned)sample.external_power, (unsigned)sample.batteryAvailable,
                       sample.batteryMillivolts, sample.battery_percent);
                lastReport = now;
            }
        }

        (void)k_msleep(1);
    }

    printk("B117D COUNTS leftUp=%u leftDown=%u rightUp=%u rightDown=%u filters=%x jackStates=%x keyStates=%x gaps=%u\n",
           leftUp, leftDown, rightUp, rightDown, filters, jackStates, keyStates, gaps);

    if((result == 0) && ((leftUp == 0U) || (leftDown == 0U) || (rightUp == 0U) || (rightDown == 0U) ||
                        (filters != 7U) || (jackStates != 3U) || (keyStates != 3U) || !sample.batteryAvailable))
    {
        result = -ENODATA;
    }

    return result;
}

int main(void)
{
    int result = diagnostics_mute();

    if(result == 0)
    {
        result = board_start();
    }

    if(result == 0)
    {
        printk("B117D START B117P3-T DAC_RESET\n");
        result = diagnostics_drawPattern();
    }

    if(result == 0)
    {
        result = diagnostics_observe();
    }

    printk("B117D END result=%d FIXTURE_REQUIRED\n", result);
    log_panic();
    board_power_down();
    return result;
}
