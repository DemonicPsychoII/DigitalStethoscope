/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @addtogroup L1_I2S
 * @{
 * @file
 * Implementation of the L1_I2S module.
 */

#include "i2s.h"

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

#define I2S_WORD_SIZE_BITS       32 /**< 24-bit sample in a 32-bit slot; equal word sizes keep dividers equal. */
#define I2S_BLOCK_SIZE_BYTES     (I2S_FRAMES_PER_BLOCK * I2S_SLOTS_PER_FRAME * sizeof(int32_t))
#define I2S_BLOCK_PERIOD_MS      ((I2S_FRAMES_PER_BLOCK * 1000) / I2S_SAMPLE_RATE_HZ)
#define I2S_BLOCK_WAIT_MS        (5 * I2S_BLOCK_PERIOD_MS) /**< P11: receive and TX-block waits. */
#define I2S_STOP_WAIT_MS         (2 * I2S_BLOCK_PERIOD_MS) /**< Allows the in-flight DMA block to complete. */
#define I2S_POOL_BLOCKS          5                         /**< P11, per pool. */
#define I2S_PRIMED_BLOCKS        4                         /**< Silent TX blocks queued before TX start (16 ms transport delay). */
#define I2S_POOL_ALIGNMENT_BYTES 4
#define I2S_MICROPHONE_NODE      DT_ALIAS(i2s_microphone)
#define I2S_DAC_NODE             DT_ALIAS(i2s_dac)

/* RX pool: one block in DMA, the driver queue, one block lent to the audio thread. */
BUILD_ASSERT(CONFIG_I2S_ESP32_RX_BLOCK_COUNT == (I2S_POOL_BLOCKS - 2), "RX driver queue must leave one pool block for DMA and one for the audio thread");
BUILD_ASSERT(CONFIG_I2S_ESP32_TX_BLOCK_COUNT >= I2S_PRIMED_BLOCKS, "The primed blocks wait in the TX driver queue before TX starts");

LOG_MODULE_REGISTER(i2s, LOG_LEVEL_INF);

static const struct device *const i2s_MicrophoneDevice = DEVICE_DT_GET(I2S_MICROPHONE_NODE);
static const struct device *const i2s_DACDevice = DEVICE_DT_GET(I2S_DAC_NODE);

/* The pools must stay in internal DMA-capable RAM; do not move them to PSRAM. */
K_MEM_SLAB_DEFINE_STATIC(i2s_ReceivePool, I2S_BLOCK_SIZE_BYTES, I2S_POOL_BLOCKS, I2S_POOL_ALIGNMENT_BYTES);
K_MEM_SLAB_DEFINE_STATIC(i2s_TransmitPool, I2S_BLOCK_SIZE_BYTES, I2S_POOL_BLOCKS, I2S_POOL_ALIGNMENT_BYTES);

/*
 * I2S_FMT_DATA_FORMAT_I2S shifts each 24-bit INMP441 sample one bit too far left on this link,
 * discarding the sign bit and wrapping loud samples. Left-justified with inverted frame clock
 * keeps the left slot on WS low and samples one bit clock earlier to align the sample.
 */
static const struct i2s_config i2s_ReceiveConfiguration = {
    .word_size = I2S_WORD_SIZE_BITS,
    .channels = I2S_SLOTS_PER_FRAME,
    .format = I2S_FMT_DATA_FORMAT_LEFT_JUSTIFIED | I2S_FMT_FRAME_CLK_INV,
    .options = I2S_OPT_FRAME_CLK_CONTROLLER | I2S_OPT_BIT_CLK_CONTROLLER,
    .frame_clk_freq = I2S_SAMPLE_RATE_HZ,
    .mem_slab = &i2s_ReceivePool,
    .block_size = I2S_BLOCK_SIZE_BYTES,
    .timeout = I2S_BLOCK_WAIT_MS,
};

static const struct i2s_config i2s_TransmitConfiguration = {
    .word_size = I2S_WORD_SIZE_BITS,
    .channels = I2S_SLOTS_PER_FRAME,
    .format = I2S_FMT_DATA_FORMAT_I2S,
    .options = I2S_OPT_FRAME_CLK_CONTROLLER | I2S_OPT_BIT_CLK_CONTROLLER,
    .frame_clk_freq = I2S_SAMPLE_RATE_HZ,
    .mem_slab = &i2s_TransmitPool,
    .block_size = I2S_BLOCK_SIZE_BYTES,
    .timeout = I2S_BLOCK_WAIT_MS,
};

static enum i2s_result i2s_getFailedLink(int microphoneFinding, int outputFinding)
{
    return (microphoneFinding != 0) ? I2S_RESULT_MICROPHONE_FAILURE : ((outputFinding != 0) ? I2S_RESULT_OUTPUT_FAILURE : I2S_RESULT_OK);
}

static enum i2s_result i2s_configureLinks(void)
{
    int error = i2s_configure(i2s_MicrophoneDevice, I2S_DIR_RX, &i2s_ReceiveConfiguration);
    if(error != 0)
    {
        LOG_ERR("Microphone configuration failed: %d", error);
        return I2S_RESULT_MICROPHONE_FAILURE;
    }

    error = i2s_configure(i2s_DACDevice, I2S_DIR_TX, &i2s_TransmitConfiguration);
    if(error != 0)
    {
        LOG_ERR("DAC configuration failed: %d", error);
        return I2S_RESULT_OUTPUT_FAILURE;
    }

    return I2S_RESULT_OK;
}

static enum i2s_result i2s_primeTransmitQueue(void)
{
    /* The driver accepts writes before TX START, and TX START fails with an empty queue. */
    for(uint32_t primedBlocks = 0U; primedBlocks < I2S_PRIMED_BLOCKS; primedBlocks++)
    {
        int32_t *transmitFrames = NULL;
        enum i2s_result result = i2s_allocateTransmitBlock(&transmitFrames);
        if(result != I2S_RESULT_OK)
        {
            return result;
        }

        (void)memset(transmitFrames, 0, I2S_BLOCK_SIZE_BYTES);
        result = i2s_transmitBlock(transmitFrames);
        if(result != I2S_RESULT_OK)
        {
            return result;
        }
    }

    return I2S_RESULT_OK;
}

enum i2s_result i2s_initialize(void)
{
    if(!device_is_ready(i2s_MicrophoneDevice))
    {
        LOG_ERR("Microphone I2S device %s is not ready", i2s_MicrophoneDevice->name);
        return I2S_RESULT_MICROPHONE_FAILURE;
    }

    if(!device_is_ready(i2s_DACDevice))
    {
        LOG_ERR("DAC I2S device %s is not ready", i2s_DACDevice->name);
        return I2S_RESULT_OUTPUT_FAILURE;
    }

    return i2s_configureLinks();
}

enum i2s_result i2s_start(void)
{
    enum i2s_result result = i2s_configureLinks();
    if(result == I2S_RESULT_OK)
    {
        result = i2s_primeTransmitQueue();
    }
    if(result != I2S_RESULT_OK)
    {
        (void)i2s_abort();
        return result;
    }

    int error = i2s_trigger(i2s_MicrophoneDevice, I2S_DIR_RX, I2S_TRIGGER_START);
    if(error != 0)
    {
        LOG_ERR("Microphone start failed: %d", error);
        (void)i2s_abort();
        return I2S_RESULT_MICROPHONE_FAILURE;
    }

    error = i2s_trigger(i2s_DACDevice, I2S_DIR_TX, I2S_TRIGGER_START);
    if(error != 0)
    {
        LOG_ERR("DAC start failed: %d", error);
        (void)i2s_abort();
        return I2S_RESULT_OUTPUT_FAILURE;
    }

    return I2S_RESULT_OK;
}

enum i2s_result i2s_stop(void)
{
    /* DROP alone loses the block in DMA; STOP lets it complete first. */
    int microphoneError = i2s_trigger(i2s_MicrophoneDevice, I2S_DIR_RX, I2S_TRIGGER_STOP);
    int outputError = i2s_trigger(i2s_DACDevice, I2S_DIR_TX, I2S_TRIGGER_STOP);
    enum i2s_result result = i2s_getFailedLink(microphoneError, outputError);
    if(result != I2S_RESULT_OK)
    {
        LOG_ERR("STOP rejected (microphone %d, DAC %d)", microphoneError, outputError);
        return result;
    }

    k_msleep(I2S_STOP_WAIT_MS);

    microphoneError = i2s_trigger(i2s_MicrophoneDevice, I2S_DIR_RX, I2S_TRIGGER_DROP);
    outputError = i2s_trigger(i2s_DACDevice, I2S_DIR_TX, I2S_TRIGGER_DROP);
    result = i2s_getFailedLink(microphoneError, outputError);
    if(result != I2S_RESULT_OK)
    {
        LOG_ERR("DROP failed (microphone %d, DAC %d)", microphoneError, outputError);
        return result;
    }

    uint32_t receiveBlocksInUse = k_mem_slab_num_used_get(&i2s_ReceivePool);
    uint32_t transmitBlocksInUse = k_mem_slab_num_used_get(&i2s_TransmitPool);
    result = i2s_getFailedLink((int)receiveBlocksInUse, (int)transmitBlocksInUse);
    if(result != I2S_RESULT_OK)
    {
        LOG_ERR("Blocks still in use after stop: RX %u, TX %u", receiveBlocksInUse, transmitBlocksInUse);
    }

    return result;
}

enum i2s_result i2s_abort(void)
{
    int microphoneError = i2s_trigger(i2s_MicrophoneDevice, I2S_DIR_RX, I2S_TRIGGER_DROP);
    int outputError = i2s_trigger(i2s_DACDevice, I2S_DIR_TX, I2S_TRIGGER_DROP);
    if((microphoneError != 0) || (outputError != 0))
    {
        LOG_ERR("DROP failed (microphone %d, DAC %d)", microphoneError, outputError);
    }

    return I2S_RESULT_OK;
}

enum i2s_result i2s_receiveBlock(int32_t **receivedFrames)
{
    void *block = NULL;
    size_t blockSize = 0U;
    int error = i2s_read(i2s_MicrophoneDevice, &block, &blockSize);

    *receivedFrames = NULL;
    if(error != 0)
    {
        LOG_ERR("Microphone read failed: %d", error);
        return I2S_RESULT_MICROPHONE_FAILURE;
    }

    if(blockSize != I2S_BLOCK_SIZE_BYTES)
    {
        LOG_ERR("Microphone block has %zu bytes instead of %zu", blockSize, I2S_BLOCK_SIZE_BYTES);
        k_mem_slab_free(&i2s_ReceivePool, block);
        return I2S_RESULT_MICROPHONE_FAILURE;
    }

    *receivedFrames = (int32_t *)block;
    return I2S_RESULT_OK;
}

enum i2s_result i2s_releaseReceivedBlock(int32_t *receivedFrames)
{
    k_mem_slab_free(&i2s_ReceivePool, receivedFrames);
    return I2S_RESULT_OK;
}

enum i2s_result i2s_allocateTransmitBlock(int32_t **transmitFrames)
{
    void *block = NULL;
    int error = k_mem_slab_alloc(&i2s_TransmitPool, &block, K_MSEC(I2S_BLOCK_WAIT_MS));
    if(error != 0)
    {
        LOG_ERR("No free TX block: %d", error);
        *transmitFrames = NULL;
        return I2S_RESULT_OUTPUT_FAILURE;
    }

    *transmitFrames = (int32_t *)block;
    return I2S_RESULT_OK;
}

enum i2s_result i2s_transmitBlock(int32_t *transmitFrames)
{
    int error = i2s_write(i2s_DACDevice, transmitFrames, I2S_BLOCK_SIZE_BYTES);
    if(error != 0)
    {
        LOG_ERR("DAC write failed: %d", error);
        k_mem_slab_free(&i2s_TransmitPool, transmitFrames);
        return I2S_RESULT_OUTPUT_FAILURE;
    }

    return I2S_RESULT_OK;
}

/** @} */
