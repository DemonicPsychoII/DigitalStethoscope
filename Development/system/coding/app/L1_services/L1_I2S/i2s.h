/***********************************************************************
 * Copyright DemonicPsychoII
 * Project: DigitalStethoscope
 ***********************************************************************/

/** @defgroup L1_I2S I2S
 * @{
 * @file
 * Adapter over the Zephyr I2S drivers for microphone RX and DAC TX.
 */

#ifndef L1_I2S_H
#define L1_I2S_H

#include <stdint.h>

#define I2S_SAMPLE_RATE_HZ   16000 /**< P01: both links. */
#define I2S_FRAMES_PER_BLOCK 64    /**< P01: one 4 ms block. */
#define I2S_SLOTS_PER_FRAME  2     /**< Two 32-bit slots per frame. */

/** Result of an I2S operation; failure values name the failed link. */
enum i2s_result
{
    I2S_RESULT_OK,
    I2S_RESULT_MICROPHONE_FAILURE,
    I2S_RESULT_OUTPUT_FAILURE,
};

/** Verify both I2S devices are ready and configure both links without starting a stream. */
enum i2s_result i2s_initialize(void);

/** Configure both links, prime 4 silent TX blocks, and start RX and TX; aborts both on failure. */
enum i2s_result i2s_start(void);

/** Stop both running links cleanly, wait for DMA completion, drop queues, and verify empty pools. */
enum i2s_result i2s_stop(void);

/** Drop both links immediately after a fault without waiting; safe to repeat. */
enum i2s_result i2s_abort(void);

/** Wait up to P11 for the next completed RX block and lend it to the caller (NULL on failure). */
enum i2s_result i2s_receiveBlock(int32_t **receivedFrames);

/** Return a lent RX block to the RX pool. */
enum i2s_result i2s_releaseReceivedBlock(int32_t *receivedFrames);

/** Wait up to P11 for a free TX block (NULL on failure). */
enum i2s_result i2s_allocateTransmitBlock(int32_t **transmitFrames);

/** Queue a filled TX block for the DAC; frees it back to the pool on failure. */
enum i2s_result i2s_transmitBlock(int32_t *transmitFrames);

#endif /* L1_I2S_H */

/** @} */
