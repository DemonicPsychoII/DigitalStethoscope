#include "pilot_codec.h"

#include "bus.h"

#include <errno.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/spinlock.h>
#include <zephyr/sys/util.h>

#define CODEC_ADDRESS                  0x18U
#define CODEC_RESET_WAIT_MS            2
#define CODEC_HEADPHONE_CHARGE_MS      1220
#define CODEC_START_TIMEOUT_MS         3000
#define CODEC_STOP_TIMEOUT_MS          500
#define CODEC_STATUS_TIMEOUT_MS        48
#define CODEC_GAIN_TIMEOUT_MS          80
#define CODEC_GAIN_MINIMUM_MS          4
#define CODEC_PAGE                     0U
#define CODEC_DIGITAL_PAGE             0U
#define CODEC_ANALOG_PAGE              1U
#define CODEC_TIMER_PAGE               3U
#define CODEC_TIMER_DIVIDER            16U
#define CODEC_SOFTWARE_RESET           1U
#define CODEC_CLOCK_SOURCE             4U
#define CODEC_NDAC                     11U
#define CODEC_MDAC                     12U
#define CODEC_DOSR_HIGH                13U
#define CODEC_DOSR_LOW                 14U
#define CODEC_INTERFACE                27U
#define CODEC_POWER_FLAGS              37U
#define CODEC_GAIN_FLAGS               38U
#define CODEC_STICKY_INTERRUPTS        44U
#define CODEC_PROCESSING_BLOCK         60U
#define CODEC_DAC_PATH                 63U
#define CODEC_DAC_MUTE                 64U
#define CODEC_LEFT_DIGITAL_VOLUME      65U
#define CODEC_RIGHT_DIGITAL_VOLUME     66U
#define CODEC_VOLUME_PIN               116U
#define CODEC_HEADPHONE_POWER          31U
#define CODEC_HEADPHONE_STARTUP        33U
#define CODEC_MIXER                    35U
#define CODEC_LEFT_ANALOG_VOLUME       36U
#define CODEC_RIGHT_ANALOG_VOLUME      37U
#define CODEC_LEFT_DRIVER              40U
#define CODEC_RIGHT_DRIVER             41U
#define CODEC_BOTH_MUTED               0x0CU
#define CODEC_BOTH_SETTLED             0x11U
#define CODEC_SHORT_MASK               0xC0U
#define CODEC_POWER_MASK               0xBBU
#define CODEC_HEADPHONES_ON            0x22U
#define CODEC_DACS_ON                  0x88U
#define CODEC_PLAYBACK_ON              (CODEC_HEADPHONES_ON | CODEC_DACS_ON)
#define CODEC_DIGITAL_MINUS_24_DB      0xD0U
#define CODEC_ANALOG_MINUS_12_DB       0x98U
#define CODEC_HEADPHONE_BIAS           0x16U
#define CODEC_HEADPHONE_BIAS_AND_POWER 0xD6U

static const struct device *const codec_Bus = DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct gpio_dt_spec codec_Reset = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), pilot_dac_reset_gpios);

/* The inhibit path requires a local GPIO with no bus or sleeping driver. */
BUILD_ASSERT(DT_SAME_NODE(DT_GPIO_CTLR(DT_PATH(zephyr_user), pilot_dac_reset_gpios), DT_NODELABEL(gpio1)), "Reset requires GPIO bank 1");
BUILD_ASSERT(DT_GPIO_PIN(DT_PATH(zephyr_user), pilot_dac_reset_gpios) == 13U, "Reset requires GPIO45");
BUILD_ASSERT(DT_GPIO_FLAGS(DT_PATH(zephyr_user), pilot_dac_reset_gpios) == GPIO_ACTIVE_LOW, "Reset must be active low");

static struct k_spinlock codec_ResetLock;
static bool codec_ResetIsConfigured;
static bool codec_Inhibited;

struct codec_setting
{
    uint8_t address;
    uint8_t value;
    uint8_t readbackMask;
};

/* clang-format off */
static const struct codec_setting codec_ClockSettings[] = {
    {CODEC_PAGE,            CODEC_DIGITAL_PAGE, 0xFFU},
    {CODEC_DAC_MUTE,        CODEC_BOTH_MUTED,   0xFFU},
    {CODEC_CLOCK_SOURCE,    0x00U,              0xFFU},
    {CODEC_NDAC,            0x81U,              0xFFU},
    {CODEC_MDAC,            0x81U,              0xFFU},
};

static const struct codec_setting codec_PlaybackSettings[] = {
    {CODEC_INTERFACE,             0x30U,                          0xFFU},
    {CODEC_PROCESSING_BLOCK,      0x01U,                          0xFFU},
    {CODEC_VOLUME_PIN,            0x00U,                          0xFFU},
    {CODEC_LEFT_DIGITAL_VOLUME,   CODEC_DIGITAL_MINUS_24_DB,      0xFFU},
    {CODEC_RIGHT_DIGITAL_VOLUME,  CODEC_DIGITAL_MINUS_24_DB,      0xFFU},
    {CODEC_PAGE,                  CODEC_TIMER_PAGE,               0xFFU},
    {CODEC_TIMER_DIVIDER,         0x84U,                          0xFFU},
    {CODEC_PAGE,                  CODEC_ANALOG_PAGE,              0xFFU},
    /* Keep D2 high, bias at half the 3.3 V rail and shut the drivers down on a short. */
    {CODEC_HEADPHONE_POWER,       CODEC_HEADPHONE_BIAS,           0xFFU},
    {CODEC_HEADPHONE_STARTUP,     0x4EU,                          0xFFU},
    {CODEC_MIXER,                 0x44U,                          0xFFU},
    {CODEC_LEFT_ANALOG_VOLUME,    CODEC_ANALOG_MINUS_12_DB,       0xFFU},
    {CODEC_RIGHT_ANALOG_VOLUME,   CODEC_ANALOG_MINUS_12_DB,       0xFFU},
    /* The driver gain status in D0 can change during the ramp. */
    {CODEC_LEFT_DRIVER,           0x06U,                          0xFEU},
    {CODEC_RIGHT_DRIVER,          0x06U,                          0xFEU},
    {CODEC_HEADPHONE_POWER,       CODEC_HEADPHONE_BIAS_AND_POWER, 0xFFU},
};

static const struct codec_setting codec_HeadphoneShutdown[] = {
    {CODEC_PAGE,             CODEC_ANALOG_PAGE,      0xFFU},
    {CODEC_LEFT_DRIVER,      0x02U,                  0xFEU},
    {CODEC_RIGHT_DRIVER,     0x02U,                  0xFEU},
    {CODEC_HEADPHONE_POWER,  CODEC_HEADPHONE_BIAS,   0xFFU},
    {CODEC_PAGE,             CODEC_DIGITAL_PAGE,     0xFFU},
};

static const struct codec_setting codec_ClockShutdown[] = {
    {CODEC_MDAC, 0x01U, 0xFFU},
    {CODEC_NDAC, 0x01U, 0xFFU},
};

static const struct codec_setting codec_StatusChecks[] = {
    {CODEC_STICKY_INTERRUPTS, 0U,                 CODEC_SHORT_MASK},
    {CODEC_POWER_FLAGS,       CODEC_PLAYBACK_ON,  CODEC_POWER_MASK},
    {CODEC_GAIN_FLAGS,        CODEC_BOTH_SETTLED, CODEC_BOTH_SETTLED},
    {CODEC_DAC_MUTE,          0U,                 0x0FU},
};
/* clang-format on */

static size_t codec_NextCheck;
static int64_t codec_StatusDeadlinesMs[ARRAY_SIZE(codec_StatusChecks)];
static int64_t codec_TransferDeadlineMs;
static int64_t codec_GainCheckAfterMs;
static int64_t codec_GainDeadlineMs;

static int codec_driveReset(bool asserted)
{
    /* Physical writes keep GPIO45 independent of the port's shared logical inversion mask. */
    return gpio_pin_set_raw(codec_Reset.port, codec_Reset.pin, asserted ? 0 : 1);
}

static int codec_holdReset(bool inhibit)
{
    const k_spinlock_key_t key = k_spin_lock(&codec_ResetLock);

    if(inhibit)
    {
        codec_Inhibited = true;
    }

    const bool ready = (codec_ResetIsConfigured || gpio_is_ready_dt(&codec_Reset));

    /* The ESP32 driver enables the output before writing its initial level. */
    int result = ready ? codec_driveReset(true) : -ENODEV;

    if((result == 0) && !codec_ResetIsConfigured)
    {
        result = gpio_pin_configure_dt(&codec_Reset, GPIO_OUTPUT_ACTIVE);
    }

    codec_ResetIsConfigured = (result == 0);

    if(result != 0)
    {
        codec_Inhibited = true;
    }

    k_spin_unlock(&codec_ResetLock, key);
    return result;
}

int pilot_codec_inhibit(void)
{
    return codec_holdReset(true);
}

int pilot_codec_assertReset(void)
{
    return codec_holdReset(false);
}

int pilot_codec_checkInhibit(void)
{
    const k_spinlock_key_t key = k_spin_lock(&codec_ResetLock);
    const int result = codec_Inhibited ? -EIO : 0;

    k_spin_unlock(&codec_ResetLock, key);
    return result;
}

static int codec_releaseReset(void)
{
    /* A competing inhibit cannot run between the latch check and the GPIO write. */
    const k_spinlock_key_t key = k_spin_lock(&codec_ResetLock);
    int result = -EIO;

    if(!codec_Inhibited && codec_ResetIsConfigured)
    {
        result = codec_driveReset(false);

        if(result != 0)
        {
            codec_Inhibited = true;
            (void)codec_driveReset(true);
        }
    }

    k_spin_unlock(&codec_ResetLock, key);
    return result;
}

static int codec_checkTransfer(void)
{
    int result = pilot_codec_checkInhibit();
    const int64_t nowMs = k_uptime_get();
    const bool gainExpired = ((codec_GainDeadlineMs != 0) && (nowMs >= codec_GainDeadlineMs));

    if((result == 0) && ((nowMs >= codec_TransferDeadlineMs) || gainExpired))
    {
        result = -ETIMEDOUT;
    }

    return result;
}

static int codec_transfer(const uint8_t *command, uint32_t length, uint8_t *response)
{
    int result = codec_checkTransfer();

    if(result == 0)
    {
        result = board_bus_take();

        if(result == 0)
        {
            result = codec_checkTransfer();

            if(result == 0)
            {
                if(response == NULL)
                {
                    result = i2c_write(codec_Bus, command, length, CODEC_ADDRESS);
                }
                else
                {
                    result = i2c_write_read(codec_Bus, CODEC_ADDRESS, command, length, response, 1U);
                }
            }

            board_bus_release();
        }
    }

    if(result == 0)
    {
        result = codec_checkTransfer();
    }

    return result;
}

static int codec_read(uint8_t address, uint8_t *value)
{
    return codec_transfer(&address, 1U, value);
}

static int codec_write(uint8_t address, uint8_t value)
{
    const uint8_t command[] = {address, value};

    return codec_transfer(command, sizeof(command), NULL);
}

static int codec_verify(uint8_t address, uint8_t mask, uint8_t expected)
{
    uint8_t actual = 0U;
    int result = codec_read(address, &actual);
    const uint8_t masked = (actual & mask);

    if((result == 0) && (masked != expected))
    {
        result = -EIO;
    }

    return result;
}

static int codec_writeChecked(uint8_t address, uint8_t value, uint8_t mask)
{
    int result = codec_write(address, value);

    if(result == 0)
    {
        result = codec_verify(address, mask, value);
    }

    return result;
}

static int codec_apply(const struct codec_setting *settings, size_t count, pilot_codec_supply_silence supplySilence)
{
    int result = 0;

    for(size_t index = 0U; (index < count) && (result == 0); ++index)
    {
        result = supplySilence();

        if(result == 0)
        {
            const struct codec_setting *setting = &settings[index];

            result = codec_writeChecked(setting->address, setting->value, setting->readbackMask);
        }
    }

    return result;
}

static int codec_setOversampling(void)
{
    /* SLAS671C Table 6-44 requires the low byte immediately after the high byte. */
    static const uint8_t oversampling[] = {CODEC_DOSR_HIGH, 0x01U, 0x00U};
    int result = codec_transfer(oversampling, sizeof(oversampling), NULL);

    if(result == 0)
    {
        result = codec_verify(CODEC_DOSR_HIGH, 0x03U, 0x01U);
    }

    if(result == 0)
    {
        result = codec_verify(CODEC_DOSR_LOW, 0xFFU, 0x00U);
    }

    return result;
}

static int codec_waitForFlags(uint8_t address, uint8_t mask, uint8_t expected, int32_t minimumMs, pilot_codec_supply_silence supplySilence)
{
    const int64_t earliestMs = (k_uptime_get() + minimumMs);
    bool ready = false;
    int result = 0;

    while((result == 0) && !ready)
    {
        result = supplySilence();
        const int64_t nowMs = k_uptime_get();

        if((result == 0) && (nowMs >= codec_TransferDeadlineMs))
        {
            result = -ETIMEDOUT;
        }

        if((result == 0) && (nowMs >= earliestMs))
        {
            uint8_t value = 0U;

            result = codec_read(address, &value);
            ready = ((value & mask) == expected);
        }
    }

    return result;
}

int pilot_codec_initialize(void)
{
    int result = pilot_codec_assertReset();

    if(result == 0)
    {
        result = pilot_codec_checkInhibit();
    }

    if(result == 0)
    {
        const bool busReady = device_is_ready(codec_Bus);

        result = busReady ? 0 : -ENODEV;
    }

    return result;
}

int pilot_codec_prepare(void)
{
    codec_TransferDeadlineMs = (k_uptime_get() + CODEC_START_TIMEOUT_MS);
    codec_GainDeadlineMs = 0;

    (void)k_msleep(CODEC_RESET_WAIT_MS);
    int result = codec_releaseReset();

    if(result == 0)
    {
        (void)k_msleep(CODEC_RESET_WAIT_MS);
        result = codec_writeChecked(CODEC_PAGE, CODEC_DIGITAL_PAGE, 0xFFU);
    }

    if(result == 0)
    {
        result = codec_write(CODEC_SOFTWARE_RESET, 1U);
    }

    if(result == 0)
    {
        (void)k_msleep(CODEC_RESET_WAIT_MS);
        result = pilot_codec_checkInhibit();
    }

    return result;
}

static int codec_checkPlayback(void)
{
    /* SLAS671C Table 6-61 clears the short flags on read, even after power recovers. */
    int result = codec_verify(CODEC_STICKY_INTERRUPTS, CODEC_SHORT_MASK, 0U);

    if(result == 0)
    {
        result = codec_verify(CODEC_POWER_FLAGS, CODEC_POWER_MASK, CODEC_PLAYBACK_ON);
    }

    return result;
}

int pilot_codec_powerUp(pilot_codec_supply_silence supplySilence)
{
    int result = codec_apply(codec_ClockSettings, ARRAY_SIZE(codec_ClockSettings), supplySilence);

    if(result == 0)
    {
        result = codec_setOversampling();
    }

    if(result == 0)
    {
        result = codec_apply(codec_PlaybackSettings, ARRAY_SIZE(codec_PlaybackSettings), supplySilence);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_LEFT_DRIVER, 0x01U, 0x01U, CODEC_HEADPHONE_CHARGE_MS, supplySilence);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_RIGHT_DRIVER, 0x01U, 0x01U, 0, supplySilence);
    }

    if(result == 0)
    {
        result = codec_writeChecked(CODEC_PAGE, CODEC_DIGITAL_PAGE, 0xFFU);
    }

    if(result == 0)
    {
        result = codec_verify(CODEC_STICKY_INTERRUPTS, CODEC_SHORT_MASK, 0U);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_POWER_FLAGS, CODEC_POWER_MASK, CODEC_HEADPHONES_ON, 0, supplySilence);
    }

    if(result == 0)
    {
        result = codec_writeChecked(CODEC_DAC_PATH, 0xD4U, 0xFFU);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_POWER_FLAGS, CODEC_POWER_MASK, CODEC_PLAYBACK_ON, 0, supplySilence);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_GAIN_FLAGS, CODEC_BOTH_SETTLED, CODEC_BOTH_SETTLED, CODEC_GAIN_MINIMUM_MS, supplySilence);
    }

    if(result == 0)
    {
        result = codec_checkPlayback();
    }

    if(result == 0)
    {
        const int64_t nowMs = k_uptime_get();

        codec_NextCheck = 0U;
        codec_TransferDeadlineMs = (nowMs + CODEC_STATUS_TIMEOUT_MS);

        for(size_t index = 0U; index < ARRAY_SIZE(codec_StatusChecks); ++index)
        {
            codec_StatusDeadlinesMs[index] = codec_TransferDeadlineMs;
        }
    }

    return result;
}

int pilot_codec_supervise(bool muted)
{
    const struct codec_setting *check = &codec_StatusChecks[codec_NextCheck];
    const int64_t startedMs = k_uptime_get();
    uint8_t value = 0U;
    int result = codec_read(check->address, &value);

    if(result == 0)
    {
        const uint8_t expected = ((check->address == CODEC_DAC_MUTE) && muted) ? CODEC_BOTH_MUTED : check->value;
        const bool matches = ((value & check->readbackMask) == expected);

        if((check->address == CODEC_GAIN_FLAGS) && (codec_GainDeadlineMs != 0))
        {
            if(matches && (startedMs >= codec_GainCheckAfterMs))
            {
                codec_GainDeadlineMs = 0;
            }
        }
        else
        {
            result = matches ? 0 : -EIO;
        }
    }

    if(result == 0)
    {
        codec_StatusDeadlinesMs[codec_NextCheck] = (startedMs + CODEC_STATUS_TIMEOUT_MS);
        codec_NextCheck = ((codec_NextCheck + 1U) % ARRAY_SIZE(codec_StatusChecks));
        codec_TransferDeadlineMs = codec_StatusDeadlinesMs[codec_NextCheck];
    }

    return result;
}

int pilot_codec_setMuted(bool muted)
{
    const uint8_t value = muted ? CODEC_BOTH_MUTED : 0U;
    const int64_t startedMs = k_uptime_get();
    int result = 0;

    if(!muted)
    {
        result = codec_checkPlayback();
    }

    if(result == 0)
    {
        result = codec_writeChecked(CODEC_DAC_MUTE, value, 0xFFU);
    }

    if(result == 0)
    {
        const int64_t nowMs = k_uptime_get();

        /* Repeated mute changes cannot extend an unconfirmed ramp indefinitely. */
        if(codec_GainDeadlineMs == 0)
        {
            codec_GainDeadlineMs = (startedMs + CODEC_GAIN_TIMEOUT_MS);
        }

        codec_GainCheckAfterMs = (nowMs + CODEC_GAIN_MINIMUM_MS);
        result = codec_checkTransfer();
    }

    return result;
}

int pilot_codec_powerDown(pilot_codec_supply_silence supplySilence)
{
    const int64_t deadlineMs = (k_uptime_get() + CODEC_STOP_TIMEOUT_MS);
    int result = pilot_codec_setMuted(true);

    if(result == 0)
    {
        codec_TransferDeadlineMs = deadlineMs;
        result = codec_waitForFlags(CODEC_GAIN_FLAGS, CODEC_BOTH_SETTLED, CODEC_BOTH_SETTLED, CODEC_GAIN_MINIMUM_MS, supplySilence);
    }

    if(result == 0)
    {
        codec_GainDeadlineMs = 0;
        result = codec_checkPlayback();
    }

    if(result == 0)
    {
        result = codec_apply(codec_HeadphoneShutdown, ARRAY_SIZE(codec_HeadphoneShutdown), supplySilence);
    }

    if(result == 0)
    {
        result = codec_verify(CODEC_STICKY_INTERRUPTS, CODEC_SHORT_MASK, 0U);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_POWER_FLAGS, CODEC_POWER_MASK, CODEC_DACS_ON, 0, supplySilence);
    }

    if(result == 0)
    {
        result = codec_writeChecked(CODEC_DAC_PATH, 0x14U, 0xFFU);
    }

    if(result == 0)
    {
        result = codec_waitForFlags(CODEC_POWER_FLAGS, CODEC_POWER_MASK, 0U, 0, supplySilence);
    }

    if(result == 0)
    {
        result = codec_apply(codec_ClockShutdown, ARRAY_SIZE(codec_ClockShutdown), supplySilence);
    }

    return result;
}
