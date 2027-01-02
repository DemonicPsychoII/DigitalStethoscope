#include "pilot_stream.h"

#include "pilot_clear.h"
#include "pilot_codec.h"
#include "pilot_microphone.h"

#include <errno.h>
#include <stddef.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2s.h>
#include <zephyr/drivers/pinctrl.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>

#define STREAM_MICROPHONE_NODE DT_NODELABEL(i2s0)
#define STREAM_DAC_NODE        DT_NODELABEL(i2s1)
#define STREAM_SAMPLE_RATE_HZ  16000U
#define STREAM_SAMPLES         64U
#define STREAM_SLOTS           2U
#define STREAM_RX_BYTES        (2U * STREAM_SAMPLES * STREAM_SLOTS * sizeof(int32_t))
#define STREAM_TX_BYTES        (STREAM_SAMPLES * STREAM_SLOTS * sizeof(int32_t))
#define STREAM_BLOCK_MS        ((STREAM_SAMPLES * 1000U) / STREAM_SAMPLE_RATE_HZ)
#define STREAM_TIMEOUT_MS      (5U * STREAM_BLOCK_MS)
#define STREAM_WARMUP_BLOCKS   3U
#define STREAM_TX_BLOCKS       4U
#define STREAM_RX_BLOCKS       (CONFIG_I2S_ESP32_RX_BLOCK_COUNT + 2U)

BUILD_ASSERT(CONFIG_I2S_ESP32_TX_BLOCK_COUNT >= STREAM_TX_BLOCKS, "Four silent blocks must fit before TX starts");
BUILD_ASSERT(CONFIG_I2S_ESP32_RX_BLOCK_COUNT >= 1, "The microphone needs a receive queue");

#if defined(CONFIG_PINCTRL_NON_STATIC)
PINCTRL_DT_DEV_CONFIG_DECLARE(STREAM_MICROPHONE_NODE);
PINCTRL_DT_DEV_CONFIG_DECLARE(STREAM_DAC_NODE);
#else
PINCTRL_DT_DEFINE(STREAM_MICROPHONE_NODE);
PINCTRL_DT_DEFINE(STREAM_DAC_NODE);
#endif

enum stream_state
{
    STREAM_UNINITIALIZED,
    STREAM_IDLE,
    STREAM_MUTED,
    STREAM_PLAYING,
    STREAM_FAULT
};

static enum stream_state stream_State;
static const struct device *const stream_Microphone = DEVICE_DT_GET(STREAM_MICROPHONE_NODE);
static const struct device *const stream_DAC = DEVICE_DT_GET(STREAM_DAC_NODE);
/* clang-format off */
static const struct gpio_dt_spec stream_IdlePins[] = {
    DT_FOREACH_PROP_ELEM_SEP(DT_PATH(zephyr_user), pilot_i2s_idle_gpios, GPIO_DT_SPEC_GET_BY_IDX, (,))
};
/* clang-format on */

/* Each DMA block must stay in internal SRAM. RX can own one block beyond the queue and one in the caller. */
K_MEM_SLAB_DEFINE_STATIC(stream_ReceivePool, STREAM_RX_BYTES, STREAM_RX_BLOCKS, 4);
K_MEM_SLAB_DEFINE_STATIC(stream_TransmitPool, STREAM_TX_BYTES, STREAM_TX_BLOCKS, 4);

static const struct i2s_config stream_ReceiveConfiguration = {
    .word_size = 32U,
    .channels = STREAM_SLOTS,
    .format = I2S_FMT_DATA_FORMAT_I2S,
    .options = I2S_OPT_FRAME_CLK_CONTROLLER | I2S_OPT_BIT_CLK_CONTROLLER,
    .frame_clk_freq = 2U * STREAM_SAMPLE_RATE_HZ,
    .mem_slab = &stream_ReceivePool,
    .block_size = STREAM_RX_BYTES,
    .timeout = STREAM_TIMEOUT_MS,
};

static const struct i2s_config stream_TransmitConfiguration = {
    .word_size = 32U,
    .channels = STREAM_SLOTS,
    .format = I2S_FMT_DATA_FORMAT_I2S,
    .options = I2S_OPT_FRAME_CLK_CONTROLLER | I2S_OPT_BIT_CLK_CONTROLLER,
    .frame_clk_freq = STREAM_SAMPLE_RATE_HZ,
    .mem_slab = &stream_TransmitPool,
    .block_size = STREAM_TX_BYTES,
    .timeout = STREAM_TIMEOUT_MS,
};

static void stream_preserveError(int *result, int error)
{
    if(*result == 0)
    {
        *result = error;
    }
}

static int stream_parkOutputs(void)
{
    int result = 0;

    /* The ESP32 GDMA stop path clears DMA state without explicitly stopping the serial clocks. */
    for(size_t index = 0U; index < ARRAY_SIZE(stream_IdlePins); ++index)
    {
        const struct gpio_dt_spec *pin = &stream_IdlePins[index];
        const bool ready = gpio_is_ready_dt(pin);
        const int error = ready ? gpio_pin_configure_dt(pin, GPIO_OUTPUT_LOW) : -ENODEV;

        stream_preserveError(&result, error);
    }

    return result;
}

static int stream_queueBlock(const int32_t *mono)
{
    void *block = NULL;
    int result = pilot_codec_checkInhibit();

    if(result == 0)
    {
        result = k_mem_slab_alloc(&stream_TransmitPool, &block, K_MSEC(STREAM_TIMEOUT_MS));
    }

    if(result == 0)
    {
        if(mono == NULL)
        {
            (void)memset(block, 0, STREAM_TX_BYTES);
        }
        else
        {
            int32_t *stereo = block;

            for(size_t index = 0U; index < STREAM_SAMPLES; ++index)
            {
                stereo[2U * index] = mono[index];
                stereo[(2U * index) + 1U] = mono[index];
            }
        }

        result = pilot_codec_checkInhibit();

        if(result == 0)
        {
            result = i2s_write(stream_DAC, block, STREAM_TX_BYTES);
        }

        if(result != 0)
        {
            pilot_clearSamples(block, STREAM_TX_BYTES);
            k_mem_slab_free(&stream_TransmitPool, block);
        }
        else
        {
            /* A successful write transfers ownership even if inhibit races the return. */
            result = pilot_codec_checkInhibit();
        }
    }

    return result;
}

static int stream_supplySilence(void)
{
    return stream_queueBlock(NULL);
}

static int stream_readBlock(int32_t *mono, bool *clipLocked, bool (*lockClip)(void))
{
    void *block = NULL;
    size_t size = 0U;
    int result = pilot_codec_checkInhibit();

    if(result == 0)
    {
        result = i2s_read(stream_Microphone, &block, &size);
    }

    if(result == 0)
    {
        if(block == NULL)
        {
            result = -EIO;
        }
        else
        {
            if(size != STREAM_RX_BYTES)
            {
                result = -EMSGSIZE;
            }
            else if((lockClip != NULL) && lockClip())
            {
                *clipLocked = true;
                pilot_microphone_advance_history(block);
            }
            else if(mono != NULL)
            {
                pilot_microphone_decimate(block, mono);
            }
            else
            {
                /* Warm-up discards whole blocks before the decimator sees any input. */
            }

            pilot_clearSamples(block, MIN(size, STREAM_RX_BYTES));
            k_mem_slab_free(&stream_ReceivePool, block);
            stream_preserveError(&result, pilot_codec_checkInhibit());
        }
    }

    return result;
}

static int stream_clearPool(const struct i2s_config *configuration, size_t count)
{
    void *blocks[MAX(STREAM_RX_BLOCKS, STREAM_TX_BLOCKS)];
    size_t held = 0U;
    int result = 0;

    /* Free slabs contain allocator links. Hold every block until each has been cleared once. */
    while((held < count) && (result == 0))
    {
        result = k_mem_slab_alloc(configuration->mem_slab, &blocks[held], K_NO_WAIT);

        if(result == 0)
        {
            pilot_clearSamples(blocks[held], configuration->block_size);
            ++held;
        }
    }

    while(held != 0U)
    {
        --held;
        k_mem_slab_free(configuration->mem_slab, blocks[held]);
    }

    return result;
}

static int stream_dropAndClear(const struct device *device, enum i2s_dir direction, const struct i2s_config *configuration, size_t count, int stopError)
{
    int result = i2s_trigger(device, direction, I2S_TRIGGER_DROP);
    const uint32_t used = k_mem_slab_num_used_get(configuration->mem_slab);

    stream_preserveError(&result, stopError);

    if((result == 0) && (used != 0U))
    {
        result = -EIO;
    }

    if(result == 0)
    {
        result = stream_clearPool(configuration, count);
    }

    return result;
}

static int stream_shutdown(int error, bool receiveStarted, bool transmitStarted)
{
    int result = error;
    int receiveStop = 0;
    int transmitStop = 0;

    stream_preserveError(&result, pilot_codec_checkInhibit());

    if(result != 0)
    {
        (void)pilot_codec_inhibit();
    }

    if(receiveStarted)
    {
        receiveStop = i2s_trigger(stream_Microphone, I2S_DIR_RX, I2S_TRIGGER_STOP);
        stream_preserveError(&result, receiveStop);
    }

    if(result == 0)
    {
        result = pilot_codec_powerDown(stream_supplySilence);
    }

    const int resetError = (result == 0) ? pilot_codec_assertReset() : pilot_codec_inhibit();

    stream_preserveError(&result, resetError);

    if(resetError != 0)
    {
        (void)pilot_codec_inhibit();
    }

    if(transmitStarted)
    {
        transmitStop = i2s_trigger(stream_DAC, I2S_DIR_TX, I2S_TRIGGER_STOP);
        stream_preserveError(&result, transmitStop);
    }

    pilot_microphone_reset();

    /* DROP alone loses the current DMA block on this driver. Let STOP finish the transfer first. */
    if(receiveStarted || transmitStarted)
    {
        (void)k_msleep(2U * STREAM_BLOCK_MS);
    }

    const int receiveError = stream_dropAndClear(stream_Microphone, I2S_DIR_RX, &stream_ReceiveConfiguration, STREAM_RX_BLOCKS, receiveStop);
    const int transmitError = stream_dropAndClear(stream_DAC, I2S_DIR_TX, &stream_TransmitConfiguration, STREAM_TX_BLOCKS, transmitStop);
    const int idleError = stream_parkOutputs();

    stream_preserveError(&result, receiveError);
    stream_preserveError(&result, transmitError);
    stream_preserveError(&result, idleError);
    stream_preserveError(&result, pilot_codec_checkInhibit());

    if(result != 0)
    {
        stream_State = STREAM_FAULT;
        (void)pilot_codec_inhibit();
    }
    else
    {
        stream_State = STREAM_IDLE;
    }

    return result;
}

static int stream_checkTransfer(int error)
{
    int result = error;

    if(error != 0)
    {
        result = stream_shutdown(error, true, true);
    }

    return result;
}

int pilot_stream_initialize(void)
{
    int result = pilot_codec_checkInhibit();

    if(result != 0)
    {
        (void)pilot_codec_inhibit();
    }
    else if(stream_State == STREAM_UNINITIALIZED)
    {
        result = pilot_codec_initialize();

        if(result == 0)
        {
            const bool microphoneReady = device_is_ready(stream_Microphone);
            const bool dacReady = device_is_ready(stream_DAC);

            result = stream_parkOutputs();

            if(!microphoneReady || !dacReady)
            {
                stream_preserveError(&result, -ENODEV);
            }
        }

        if(result == 0)
        {
            result = i2s_configure(stream_Microphone, I2S_DIR_RX, &stream_ReceiveConfiguration);
            stream_preserveError(&result, pilot_codec_checkInhibit());
        }

        if(result == 0)
        {
            result = i2s_configure(stream_DAC, I2S_DIR_TX, &stream_TransmitConfiguration);
        }

        stream_preserveError(&result, pilot_codec_checkInhibit());

        if(result == 0)
        {
            stream_State = STREAM_IDLE;
        }
    }
    else if(stream_State == STREAM_FAULT)
    {
        result = -EIO;
    }
    else if(stream_State != STREAM_IDLE)
    {
        result = -EBUSY;
    }
    else
    {
        /* Repeated initialization leaves the idle hardware in reset. */
    }

    return result;
}

int pilot_stream_start(void)
{
    return pilot_stream_start_guarded(NULL);
}

int pilot_stream_start_guarded(bool (*permitted)(void))
{
    int result = pilot_codec_checkInhibit();

    if(result != 0)
    {
        (void)pilot_codec_inhibit();
    }
    else if(stream_State == STREAM_UNINITIALIZED)
    {
        result = -ENODEV;
    }
    else if(stream_State == STREAM_FAULT)
    {
        result = -EIO;
    }
    else if(stream_State != STREAM_IDLE)
    {
        result = -EALREADY;
    }
    else
    {
        bool receiveStarted = false;
        bool transmitStarted = false;

        pilot_microphone_reset();
        result = pinctrl_apply_state(PINCTRL_DT_DEV_CONFIG_GET(STREAM_DAC_NODE), PINCTRL_STATE_DEFAULT);

        if(result == 0)
        {
            result = pilot_codec_prepare();
        }

        for(size_t index = 0U; (index < STREAM_TX_BLOCKS) && (result == 0); ++index)
        {
            result = stream_supplySilence();
        }

        if(result == 0)
        {
            result = i2s_trigger(stream_DAC, I2S_DIR_TX, I2S_TRIGGER_START);
            transmitStarted = (result == 0);
        }

        if(result == 0)
        {
            result = pilot_codec_powerUp(stream_supplySilence);
        }

        if(result == 0)
        {
            result = pinctrl_apply_state(PINCTRL_DT_DEV_CONFIG_GET(STREAM_MICROPHONE_NODE), PINCTRL_STATE_DEFAULT);
        }

        if((result == 0) && (permitted != NULL) && !permitted())
        {
            result = stream_shutdown(0, false, transmitStarted);
            return result == 0 ? -ECANCELED : result;
        }

        if(result == 0)
        {
            result = i2s_trigger(stream_Microphone, I2S_DIR_RX, I2S_TRIGGER_START);
            receiveStarted = (result == 0);
        }

        for(size_t index = 0U; (index < STREAM_WARMUP_BLOCKS) && (result == 0); ++index)
        {
            if((permitted != NULL) && !permitted())
            {
                result = stream_shutdown(0, receiveStarted, transmitStarted);
                return result == 0 ? -ECANCELED : result;
            }
            result = stream_readBlock(NULL, NULL, NULL);

            if(result == 0)
            {
                result = stream_supplySilence();
            }
        }

        stream_preserveError(&result, pilot_codec_checkInhibit());

        if(result == 0)
        {
            stream_State = STREAM_MUTED;
        }
        else
        {
            result = stream_shutdown(result, receiveStarted, transmitStarted);
        }
    }

    return result;
}

static int stream_receive(int32_t *mono, bool *clipLocked, bool (*lockClip)(void), void (*unlockClip)(void))
{
    int result = -EPIPE;

    if((stream_State == STREAM_MUTED) || (stream_State == STREAM_PLAYING))
    {
        const int error = (mono == NULL) ? -EINVAL : stream_readBlock(mono, clipLocked, lockClip);

        if((error != 0) && (clipLocked != NULL) && *clipLocked)
        {
            unlockClip();
            *clipLocked = false;
        }

        result = stream_checkTransfer(error);
    }

    if((result != 0) && (mono != NULL))
    {
        (void)memset(mono, 0, STREAM_SAMPLES * sizeof(int32_t));
    }

    return result;
}

int pilot_stream_receive(int32_t mono[64])
{
    return stream_receive(mono, NULL, NULL, NULL);
}

int pilot_stream_receive_selected(int32_t mono[64], bool *clipLocked, bool (*lockClip)(void), void (*unlockClip)(void))
{
    *clipLocked = false;
    return stream_receive(mono, clipLocked, lockClip, unlockClip);
}

int pilot_stream_transmit(const int32_t mono[64])
{
    int result = -EPIPE;

    if((stream_State == STREAM_MUTED) || (stream_State == STREAM_PLAYING))
    {
        const bool muted = (stream_State == STREAM_MUTED);
        int error = (mono == NULL) ? -EINVAL : pilot_codec_supervise(muted);

        if(error == 0)
        {
            error = stream_queueBlock(muted ? NULL : mono);
        }

        result = stream_checkTransfer(error);
    }

    return result;
}

int pilot_stream_set_muted(bool muted)
{
    int result = -EPIPE;

    if((stream_State == STREAM_MUTED) || (stream_State == STREAM_PLAYING))
    {
        const enum stream_state requested = muted ? STREAM_MUTED : STREAM_PLAYING;

        result = pilot_codec_checkInhibit();

        if((result == 0) && (requested != stream_State))
        {
            result = pilot_codec_setMuted(muted);
        }

        result = stream_checkTransfer(result);

        if(result == 0)
        {
            stream_State = requested;
        }
    }
    else if((stream_State == STREAM_IDLE) && muted)
    {
        result = pilot_codec_checkInhibit();
    }
    else
    {
        /* Unmute is valid only after the hardware startup sequence succeeds. */
    }

    return result;
}

int pilot_stream_stop(void)
{
    int result = pilot_codec_checkInhibit();

    if((stream_State == STREAM_MUTED) || (stream_State == STREAM_PLAYING))
    {
        result = stream_shutdown(0, true, true);
    }
    else if(stream_State == STREAM_FAULT)
    {
        (void)pilot_codec_inhibit();
        (void)stream_parkOutputs();
        result = -EIO;
    }
    else if(result != 0)
    {
        (void)pilot_codec_inhibit();
    }
    else
    {
        /* There are no owned blocks before start or after a completed stop. */
    }

    return result;
}

int pilot_stream_inhibit(void)
{
    return pilot_codec_inhibit();
}
