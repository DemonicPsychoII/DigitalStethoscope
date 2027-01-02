#include "mock_zephyr.h"
#include "bus.h"
#include "pilot_microphone.h"
#include "pilot_stream.h"

#undef NDEBUG
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <pthread.h>
#endif

#define TEST_FREE_LINK INT32_C(0x13572468)

const struct device test_Devices[4] = {{TEST_i2s0}, {TEST_i2s1}, {TEST_i2c0}, {TEST_gpio1}};

enum test_fault
{
    TEST_OK,
    TEST_MISSING_BUS,
    TEST_CONFIGURE,
    TEST_RESET_NOT_READY,
    TEST_PRELOAD,
    TEST_RESET_CONFIGURE,
    TEST_RESET_RELEASE,
    TEST_RESET_ASSERT,
    TEST_PIN_ROUTING,
    TEST_START_TX,
    TEST_START_RX,
    TEST_BAD_GAIN,
    TEST_HEADPHONE_TIMEOUT,
    TEST_DAC_TIMEOUT,
    TEST_START_GAIN_TIMEOUT,
    TEST_MUTE_TIMEOUT,
    TEST_SHUTDOWN_TIMEOUT,
    TEST_SHORT,
    TEST_ALLOCATION_TIMEOUT,
    TEST_WRITE,
    TEST_READ,
    TEST_MALFORMED_SIZE,
    TEST_OVERSIZED,
    TEST_NULL_BLOCK,
    TEST_STOP,
    TEST_DROP,
    TEST_LOST_BLOCK,
    TEST_CLEAR_FAILURE,
    TEST_STICKY_START,
    TEST_STICKY_UNMUTE,
    TEST_DELAYED_UNMUTE,
    TEST_STALE_BUS_WAIT,
    TEST_STICKY_STOP,
    TEST_STICKY_SHUTDOWN,
    TEST_STATUS_DELAY,
    TEST_STALE,
    TEST_LEFT_SHORT,
    TEST_RIGHT_SHORT,
    TEST_MISSING_DAC,
    TEST_MISSING_HEADPHONE,
    TEST_SPEAKER_ON,
    TEST_GAIN_CHANGED,
    TEST_MUTE_CHANGED,
    TEST_MUTED_SHORT,
    TEST_MUTED_GAIN,
    TEST_MUTED_COMMAND,
    TEST_MUTE_RAMP,
    TEST_UNMUTE_RAMP,
    TEST_REPEATED_RAMP,
    TEST_NULL_RX,
    TEST_NULL_TX,
    TEST_INHIBIT_UNINITIALIZED,
    TEST_INHIBIT_INITIALIZING,
    TEST_INHIBIT_IDLE,
    TEST_INHIBIT_PREPARE,
    TEST_INHIBIT_RELEASE,
    TEST_INHIBIT_BUS_WAIT,
    TEST_INHIBIT_TRANSFER,
    TEST_INHIBIT_CHARGE,
    TEST_INHIBIT_MUTED,
    TEST_INHIBIT_PLAYING,
    TEST_INHIBIT_READ,
    TEST_INHIBIT_ALLOCATION,
    TEST_INHIBIT_WRITE,
    TEST_INHIBIT_SHUTDOWN,
    TEST_INHIBIT_GPIO_ERROR
};

struct test_link
{
    const struct i2s_config *configuration;
    void *waiting[5];
    uint32_t checksums[5];
    size_t count;
    bool running;
    bool stopping;
    bool pinsEnabled;
    bool dropped;
};

static struct test_link test_Input;
static struct test_link test_Output;
static enum test_fault test_Fault;
static int64_t test_TimeMs;
static int64_t test_BusReadyMs;
static int64_t test_ResetMs;
static int64_t test_HeadphonesReadyMs;
static int64_t test_GainReadyMs;
static unsigned int test_Transactions;
static unsigned int test_NackAt;
static unsigned int test_RejectAt;
static unsigned int test_Takes;
static unsigned int test_Releases;
static unsigned int test_TransfersInGuard;
static unsigned int test_ReleaseEdges;
static unsigned int test_ReadyChecks;
static unsigned int test_StatusReads[128];
static unsigned int test_ClearedBlocks;
static unsigned int test_Parked;
static unsigned int test_Captured;
static uint8_t test_Registers[4][128];
static uint8_t test_Page;
static bool test_ResetAsserted;
static bool test_ResetPreloaded;
static bool test_ResetConfigured;
static bool test_BusHeld;
static bool test_Inhibiting;
static bool test_InhibitCompleted;
static bool test_JoinAfterRelease;
static struct k_spinlock *test_ResetLock;
static void *test_ClearBeforeFree;
static size_t test_ClearBytes;
static int32_t *test_LostBlock;
static int32_t test_InputFrames[256];
static bool test_ClipAvailable;
static bool test_NextClipAvailable;
static bool test_ClipLocked;
static unsigned int test_ClipSelections;
static int32_t test_LastOutput[128];

#ifdef _WIN32
static SRWLOCK test_Mutex = SRWLOCK_INIT;
static HANDLE test_Thread;

static DWORD WINAPI test_inhibitThread(LPVOID context)
#else
static pthread_mutex_t test_Mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_t test_Thread;

static void *test_inhibitThread(void *context)
#endif
{
    (void)context;
    assert(pilot_stream_inhibit() == 0);
    assert(pilot_stream_inhibit() == 0);
    return 0;
}

static void test_beginInhibit(void)
{
    assert(!test_Inhibiting && !test_InhibitCompleted);
    test_Inhibiting = true;
#ifdef _WIN32
    test_Thread = CreateThread(NULL, 0U, test_inhibitThread, NULL, 0U, NULL);
    assert(test_Thread != NULL);
#else
    assert(pthread_create(&test_Thread, NULL, test_inhibitThread, NULL) == 0);
#endif
}

static void test_finishInhibit(void)
{
#ifdef _WIN32
    assert(WaitForSingleObject(test_Thread, 5000U) == WAIT_OBJECT_0);
    assert(CloseHandle(test_Thread));
#else
    assert(pthread_join(test_Thread, NULL) == 0);
#endif
    assert(test_ResetAsserted);
    test_Inhibiting = false;
    test_InhibitCompleted = true;
}

static void test_interrupt(enum test_fault point)
{
    if((test_Fault == point) && !test_InhibitCompleted)
    {
        test_beginInhibit();
        test_finishInhibit();
    }
}

k_spinlock_key_t k_spin_lock(struct k_spinlock *lock)
{
#ifdef _WIN32
    AcquireSRWLockExclusive(&test_Mutex);
#else
    assert(pthread_mutex_lock(&test_Mutex) == 0);
#endif
    assert((test_ResetLock == NULL) || (test_ResetLock == lock));
    assert(!lock->held);
    test_ResetLock = lock;
    lock->held = true;
    return 42U;
}

void k_spin_unlock(struct k_spinlock *lock, k_spinlock_key_t key)
{
    const bool join = test_JoinAfterRelease;

    assert((key == 42U) && (test_ResetLock == lock) && lock->held);
    test_JoinAfterRelease = false;
    lock->held = false;
#ifdef _WIN32
    ReleaseSRWLockExclusive(&test_Mutex);
#else
    assert(pthread_mutex_unlock(&test_Mutex) == 0);
#endif

    if(join)
    {
        test_finishInhibit();
    }
}

static void test_checkCanWait(void)
{
    assert(!test_Inhibiting && !test_BusHeld);
    assert((test_ResetLock == NULL) || !test_ResetLock->held);
}

static uint32_t test_checksum(const void *block, size_t bytes)
{
    const uint8_t *samples = block;
    uint32_t hash = UINT32_C(2166136261);

    for(size_t index = 0U; index < bytes; ++index)
    {
        hash = ((hash ^ samples[index]) * UINT32_C(16777619));
    }

    return hash;
}

static void test_enqueue(struct test_link *link, void *block)
{
    assert(link->count < ARRAY_SIZE(link->waiting));
    link->checksums[link->count] = test_checksum(block, link->configuration->block_size);
    link->waiting[link->count++] = block;
}

static void *test_acquire(struct k_mem_slab *slab)
{
    unsigned int index = 0U;

    while((index < slab->count) && ((slab->owned & (1U << index)) != 0U))
    {
        ++index;
    }

    assert(index < slab->count);
    int32_t *block = &slab->storage[(index * slab->bytes) / sizeof(int32_t)];

    if((slab->released & (1U << index)) != 0U)
    {
        assert(*block == TEST_FREE_LINK);
    }

    slab->owned |= (1U << index);
    return block;
}

void k_mem_slab_free(struct k_mem_slab *slab, void *block)
{
    test_checkCanWait();
    const ptrdiff_t offset = (int32_t *)block - slab->storage;

    assert(offset >= 0);
    const size_t bytes = ((size_t)offset * sizeof(int32_t));
    const size_t index = (bytes / slab->bytes);

    assert((bytes % slab->bytes) == 0U);
    assert(index < slab->count);
    assert((slab->owned & (1U << index)) != 0U);

    if(block == test_ClearBeforeFree)
    {
        const uint8_t *data = block;

        for(size_t byte = 0U; byte < test_ClearBytes; ++byte)
        {
            assert(data[byte] == 0U);
        }

        test_ClearBeforeFree = NULL;
    }

    *(int32_t *)block = TEST_FREE_LINK;
    slab->released |= (1U << index);
    slab->owned &= ~(1U << index);
}

uint32_t k_mem_slab_num_used_get(struct k_mem_slab *slab)
{
    test_checkCanWait();
    uint32_t count = 0U;

    for(unsigned int index = 0U; index < slab->count; ++index)
    {
        count += ((slab->owned >> index) & 1U);
    }

    return count;
}

static void *test_dequeue(struct test_link *link)
{
    assert(link->count != 0U);
    void *block = link->waiting[0];

    assert(test_checksum(block, link->configuration->block_size) == link->checksums[0]);
    --link->count;
    (void)memmove(link->waiting, link->waiting + 1, link->count * sizeof(void *));
    (void)memmove(link->checksums, link->checksums + 1, link->count * sizeof(uint32_t));
    return block;
}

static void test_tick(void)
{
    assert(!test_ClipLocked);
    test_TimeMs += 4;

    if(test_Output.running)
    {
        k_mem_slab_free(test_Output.configuration->mem_slab, test_dequeue(&test_Output));
        test_Output.running = !test_Output.stopping;
        assert(!test_Output.running || (test_Output.count != 0U));
    }

    if(test_Input.running)
    {
        assert(test_Input.count < CONFIG_I2S_ESP32_RX_BLOCK_COUNT);
        int32_t *frames = test_acquire(test_Input.configuration->mem_slab);

        (void)memcpy(frames, test_InputFrames, sizeof(test_InputFrames));

        if(test_Captured < 3U)
        {
            (void)memset(frames, 0x7F, sizeof(test_InputFrames));
        }

        ++test_Captured;
        test_enqueue(&test_Input, frames);
        test_ClipAvailable = test_NextClipAvailable;
        test_Input.running = !test_Input.stopping;
    }
}

int k_mem_slab_alloc(struct k_mem_slab *slab, void **block, uint32_t timeoutMs)
{
    test_checkCanWait();

    if(timeoutMs == K_NO_WAIT)
    {
        struct test_link *link = (slab == test_Input.configuration->mem_slab) ? &test_Input : &test_Output;

        assert(!link->running && link->dropped && (link->count == 0U));
        assert(test_ResetAsserted && (test_LostBlock == NULL || link != &test_Input));
        assert((test_Fault != TEST_STOP) || (link != &test_Input));

        if((test_Fault == TEST_CLEAR_FAILURE) && (link == &test_Input) && (test_ClearedBlocks == 2U))
        {
            return -ENOMEM;
        }

        ++test_ClearedBlocks;
        *block = test_acquire(slab);
        return 0;
    }

    assert(timeoutMs == 20U);
    assert(slab == test_Output.configuration->mem_slab);
    test_interrupt(TEST_INHIBIT_ALLOCATION);

    if(test_Fault == TEST_ALLOCATION_TIMEOUT)
    {
        return -EAGAIN;
    }

    if(k_mem_slab_num_used_get(slab) == slab->count)
    {
        assert(test_Output.running);
        test_tick();
    }

    *block = test_acquire(slab);
    return 0;
}

int32_t k_msleep(int32_t delayMs)
{
    test_checkCanWait();

    if((delayMs == 2) && test_ResetAsserted)
    {
        test_interrupt(TEST_INHIBIT_PREPARE);
    }

    while(delayMs >= 4)
    {
        test_tick();
        delayMs -= 4;
    }

    test_TimeMs += delayMs;
    return 0;
}

int64_t k_uptime_get(void)
{
    assert(!test_Inhibiting && !test_ResetLock->held);
    return test_TimeMs;
}

bool device_is_ready(const struct device *device)
{
    test_checkCanWait();
    assert(test_ResetAsserted);
    ++test_ReadyChecks;
    return (device->identity != TEST_i2c0) || (test_Fault != TEST_MISSING_BUS);
}

bool gpio_is_ready_dt(const struct gpio_dt_spec *pin)
{
    if(pin->port != NULL)
    {
        assert(test_ResetLock->held && (pin->port->identity == TEST_gpio1) && (pin->pin == 13U));
        return test_Fault != TEST_RESET_NOT_READY;
    }

    test_checkCanWait();
    assert(test_ResetAsserted);
    return pin->pin <= 42U;
}

int gpio_pin_configure_dt(const struct gpio_dt_spec *pin, unsigned int mode)
{
    if(pin->port != NULL)
    {
        assert(test_ResetLock->held && (pin->port->identity == TEST_gpio1) && (pin->pin == 13U));
        assert(test_ResetPreloaded);
        assert(mode == GPIO_OUTPUT_ACTIVE);

        if(test_Fault == TEST_RESET_CONFIGURE)
        {
            return -EIO;
        }

        test_ResetMs = test_TimeMs;
        test_ResetAsserted = true;
        test_ResetConfigured = true;
    }
    else
    {
        test_checkCanWait();
        assert(test_ResetAsserted);
        assert(mode == GPIO_OUTPUT_LOW);
        ++test_Parked;
        test_Input.pinsEnabled = false;
        test_Output.pinsEnabled = false;
    }

    return 0;
}

int gpio_pin_set_raw(const struct device *port, unsigned int pin, int value)
{
    assert(test_ResetLock->held && (port->identity == TEST_gpio1) && (pin == 13U));

    if(!test_ResetConfigured)
    {
        assert(value == 0);
        test_ResetPreloaded = (test_Fault != TEST_PRELOAD);
        return test_ResetPreloaded ? 0 : -EIO;
    }

    if(value == 1)
    {
        assert(!test_Inhibiting && !test_InhibitCompleted);
        assert(test_ResetAsserted && (test_TimeMs > test_ResetMs));

        if(test_Fault == TEST_RESET_RELEASE)
        {
            return -EIO;
        }

        if(test_Fault == TEST_INHIBIT_RELEASE)
        {
            test_JoinAfterRelease = true;
            test_beginInhibit();
        }

        ++test_ReleaseEdges;
        test_ResetAsserted = false;
        test_Page = 0U;
        test_BusReadyMs = (test_TimeMs + 1);
    }
    else
    {
        assert(value == 0);

        if((test_Fault == TEST_RESET_ASSERT) || (test_Fault == TEST_INHIBIT_GPIO_ERROR))
        {
            test_ResetConfigured = false;
            test_ResetPreloaded = false;
            return -EIO;
        }

        if(!test_ResetAsserted)
        {
            test_ResetMs = test_TimeMs;
        }

        test_ResetAsserted = true;
    }

    return 0;
}

int pinctrl_apply_state(const struct device *device, unsigned int state)
{
    test_checkCanWait();
    assert(state == PINCTRL_STATE_DEFAULT);
    assert(test_Parked >= 6U);

    if(device->identity == TEST_i2s1)
    {
        assert(test_ResetAsserted);
        test_Output.pinsEnabled = true;
    }
    else
    {
        assert(device->identity == TEST_i2s0);
        test_Input.pinsEnabled = true;
    }

    return (test_Fault == TEST_PIN_ROUTING) ? -EIO : 0;
}

int i2s_configure(const struct device *device, enum i2s_dir direction, const struct i2s_config *configuration)
{
    test_checkCanWait();
    assert(test_ResetAsserted);
    assert(configuration->channels == 2U);
    assert(configuration->word_size == 32U);
    assert(configuration->format == I2S_FMT_DATA_FORMAT_I2S);
    assert(configuration->options == 0U);
    assert(configuration->timeout == 20);
    assert(configuration->block_size == configuration->mem_slab->bytes);
    assert(configuration->block_size == (configuration->frame_clk_freq / 250U) * 8U);

    if(direction == I2S_DIR_RX)
    {
        assert(device->identity == TEST_i2s0);
        assert(configuration->frame_clk_freq * 64U == 2048000U);
        assert(configuration->block_size == 1024U);
        test_Input.configuration = configuration;
        test_interrupt(TEST_INHIBIT_INITIALIZING);
    }
    else
    {
        assert(device->identity == TEST_i2s1);
        assert(configuration->frame_clk_freq * 64U == 1024000U);
        assert(configuration->block_size == 512U);
        test_Output.configuration = configuration;
    }

    return (test_Fault == TEST_CONFIGURE) ? -ENOTSUP : 0;
}

int i2s_trigger(const struct device *device, enum i2s_dir direction, enum i2s_trigger_cmd command)
{
    test_checkCanWait();
    const bool input = (direction == I2S_DIR_RX);
    struct test_link *link = input ? &test_Input : &test_Output;

    assert(device->identity == (input ? TEST_i2s0 : TEST_i2s1));

    if(command == I2S_TRIGGER_START)
    {
        assert(!link->running && link->pinsEnabled);

        if(input)
        {
            assert(test_Output.running && (test_Registers[0][63] == 0xD4U));
            assert(test_Registers[0][64] == 0x0CU);
            test_Captured = 0U;
        }
        else
        {
            assert(test_Output.count == 4U);
            assert(!test_ResetAsserted);
        }

        if((input && (test_Fault == TEST_START_RX)) || (!input && (test_Fault == TEST_START_TX)))
        {
            return -EIO;
        }

        link->running = true;
        link->stopping = false;
        link->dropped = false;
    }
    else if(command == I2S_TRIGGER_STOP)
    {
        assert(link->running);

        if(!input)
        {
            assert(test_ResetAsserted || (test_Fault == TEST_RESET_ASSERT));
        }
        else
        {
            test_interrupt(TEST_INHIBIT_SHUTDOWN);
        }

        link->stopping = true;

        if(input && (test_Fault == TEST_STOP))
        {
            link->running = false;
            return -EIO;
        }
    }
    else
    {
        assert(command == I2S_TRIGGER_DROP);
        assert(!link->running);

        if(input && (test_Fault == TEST_DROP))
        {
            return -EIO;
        }

        while(link->count != 0U)
        {
            k_mem_slab_free(link->configuration->mem_slab, test_dequeue(link));
        }

        link->dropped = true;

        if(input && (test_Fault == TEST_LOST_BLOCK))
        {
            test_LostBlock = test_acquire(link->configuration->mem_slab);
            *test_LostBlock = 123456;
        }
    }

    return 0;
}

int i2s_write(const struct device *device, void *block, size_t size)
{
    test_checkCanWait();
    assert(device->identity == TEST_i2s1);
    assert(size == sizeof(test_LastOutput));
    assert(test_Output.count < CONFIG_I2S_ESP32_TX_BLOCK_COUNT);

    if(test_Fault == TEST_WRITE)
    {
        test_ClearBeforeFree = block;
        test_ClearBytes = size;
        return -EAGAIN;
    }

    (void)memcpy(test_LastOutput, block, size);

    if((test_Registers[0][64] & 0x0CU) != 0U)
    {
        for(size_t index = 0U; index < ARRAY_SIZE(test_LastOutput); ++index)
        {
            assert(test_LastOutput[index] == 0);
        }
    }

    test_enqueue(&test_Output, block);
    test_interrupt(TEST_INHIBIT_WRITE);

    if((test_Registers[1][31] == 0xD6U) && (test_Page == 1U))
    {
        test_interrupt(TEST_INHIBIT_CHARGE);
    }

    return 0;
}

int i2s_read(const struct device *device, void **block, size_t *size)
{
    test_checkCanWait();
    assert((device->identity == TEST_i2s0) && test_Input.running);

    if(test_Fault == TEST_READ)
    {
        return -EAGAIN;
    }

    if(test_Fault == TEST_NULL_BLOCK)
    {
        *block = NULL;
        *size = sizeof(test_InputFrames);
        return 0;
    }

    if(test_Input.count == 0U)
    {
        test_tick();
    }

    *block = test_dequeue(&test_Input);
    *size = (test_Fault == TEST_MALFORMED_SIZE) ? 1020U : 1024U;

    if(test_Fault == TEST_OVERSIZED)
    {
        *size = SIZE_MAX;
    }

    assert(test_ClearBeforeFree == NULL);
    test_ClearBeforeFree = *block;
    test_ClearBytes = MIN(*size, sizeof(test_InputFrames));
    test_interrupt(TEST_INHIBIT_READ);
    return 0;
}

int board_bus_take(void)
{
    test_checkCanWait();
    assert(!test_InhibitCompleted);
    ++test_Takes;

    if(test_Takes == test_RejectAt)
    {
        return -EBUSY;
    }

    test_interrupt(TEST_INHIBIT_BUS_WAIT);

    if(test_Fault == TEST_STALE_BUS_WAIT)
    {
        test_TimeMs += 48;
    }

    test_TransfersInGuard = 0U;
    test_BusHeld = true;
    return 0;
}

void board_bus_release(void)
{
    assert(!test_Inhibiting && test_BusHeld && !test_ResetLock->held);
    assert((test_TransfersInGuard == 1U) || ((test_TransfersInGuard == 0U) && (test_InhibitCompleted || (test_Fault == TEST_STALE_BUS_WAIT))));
    test_BusHeld = false;
    ++test_Releases;
}

static bool test_busFailure(const struct device *device, uint16_t address)
{
    assert(!test_Inhibiting && test_BusHeld && !test_ResetLock->held);
    assert(!test_InhibitCompleted && (test_TransfersInGuard == 0U));
    assert(device->identity == TEST_i2c0);
    assert(address == 0x18U);
    assert(!test_ResetAsserted && (test_TimeMs >= test_BusReadyMs));
    ++test_TransfersInGuard;
    ++test_Transactions;
    test_interrupt(TEST_INHIBIT_TRANSFER);

    if((test_Fault == TEST_STATUS_DELAY) || (test_Fault == TEST_DELAYED_UNMUTE))
    {
        test_TimeMs += 48;
    }

    return test_Transactions == test_NackAt;
}

int i2c_write(const struct device *device, const uint8_t *bytes, uint32_t count, uint16_t address)
{
    if(test_busFailure(device, address))
    {
        return -ENXIO;
    }

    if(count == 3U)
    {
        assert(test_Output.running && (test_Page == 0U) && (bytes[0] == 13U));
        test_Registers[0][13] = bytes[1];
        test_Registers[0][14] = bytes[2];
        return 0;
    }

    assert(count == 2U);
    const uint8_t reg = bytes[0];
    const uint8_t value = bytes[1];

    if(reg == 0U)
    {
        assert((value == 0U) || (value == 1U) || (value == 3U));
        test_Page = value;
    }
    else if((test_Page == 0U) && (reg == 1U))
    {
        assert(value == 1U);
        (void)memset(test_Registers, 0, sizeof(test_Registers));
        test_Registers[0][64] = 0x0CU;
        test_BusReadyMs = (test_TimeMs + 1);
    }
    else
    {
        assert(test_Output.running);
        assert(reg < 128U);

        if(test_Page == 0U)
        {
            assert((reg != 13U) && (reg != 14U));
            assert((reg != 37U) && (reg != 38U) && (reg != 44U));

            if(reg == 63U)
            {
                assert(test_Registers[0][64] == 0x0CU);

                if(value == 0xD4U)
                {
                    assert(test_TimeMs >= test_HeadphonesReadyMs);
                    assert(test_Registers[1][31] == 0xD6U);
                }
                else
                {
                    assert(test_Registers[1][31] == 0x16U);
                }
            }

            if(reg == 64U)
            {
                assert((value == 0U) || (value == 0x0CU));
                assert((value != 0U) || (test_Registers[0][63] == 0xD4U));
                test_GainReadyMs = (test_TimeMs + 24);
            }

            if((reg == 12U) && (value == 0x01U))
            {
                assert(test_Registers[0][63] == 0x14U);
                assert(test_Registers[0][11] == 0x81U);
            }

            if((reg == 11U) && (value == 0x01U))
            {
                assert(test_Registers[0][12] == 0x01U);
            }
        }
        else if(test_Page == 3U)
        {
            assert((reg == 16U) && (value == 0x84U));
        }
        else
        {
            assert(test_Registers[0][64] == 0x0CU);
            assert((reg != 32U) && (reg != 38U) && (reg != 42U) && (reg != 63U));

            if((reg == 31U) && (value == 0xD6U))
            {
                if(test_Fault == TEST_STICKY_START)
                {
                    test_Registers[0][44] = 0x80U;
                }

                assert(test_Registers[1][33] == 0x4EU);
                assert(test_Registers[1][35] == 0x44U);
                assert(test_Registers[1][36] == 0x98U);
                assert(test_Registers[1][37] == 0x98U);
                assert(test_Registers[1][40] == 0x06U);
                assert(test_Registers[1][41] == 0x06U);
                test_HeadphonesReadyMs = (test_TimeMs + 1260);
            }

            if((reg == 31U) && (test_Registers[1][31] == 0xD6U))
            {
                if(test_Fault == TEST_STICKY_SHUTDOWN)
                {
                    test_Registers[0][44] = 0x40U;
                }

                assert(test_TimeMs >= test_GainReadyMs);
                assert(test_Registers[1][40] == 0x02U);
                assert(test_Registers[1][41] == 0x02U);
            }
        }

        test_Registers[test_Page][reg] = value;
    }

    return 0;
}

int i2c_write_read(const struct device *device, uint16_t address, const void *command, size_t length, void *response, size_t count)
{
    assert((length == 1U) && (count == 1U));
    const uint8_t reg = *(const uint8_t *)command;
    uint8_t *value = response;

    if(test_busFailure(device, address))
    {
        return -ENXIO;
    }

    assert(reg < 128U);
    *value = test_Registers[test_Page][reg];

    if(test_Page == 0U)
    {
        ++test_StatusReads[reg];
    }

    if(reg == 0U)
    {
        *value = test_Page;
    }
    else if((test_Page == 0U) && (reg == 37U))
    {
        *value = 0x44U;

        if(((test_Registers[1][31] == 0xD6U) && (test_Fault != TEST_SHORT)) || (test_Fault == TEST_SHUTDOWN_TIMEOUT))
        {
            *value |= 0x22U;
        }

        if((test_Registers[0][63] == 0xD4U) && (test_Fault != TEST_DAC_TIMEOUT))
        {
            *value |= 0x88U;
        }

        if(test_Fault == TEST_MISSING_DAC)
        {
            *value &= 0xF7U;
        }

        if(test_Fault == TEST_MISSING_HEADPHONE)
        {
            *value &= 0xDFU;
        }

        if(test_Fault == TEST_SPEAKER_ON)
        {
            *value |= 0x10U;
        }
    }
    else if((test_Page == 0U) && (reg == 38U))
    {
        const bool stalled = ((test_Fault == TEST_MUTE_TIMEOUT) || (test_Fault == TEST_UNMUTE_RAMP) ||
                              (test_Fault == TEST_MUTE_RAMP) || (test_Fault == TEST_START_GAIN_TIMEOUT));

        *value = ((test_TimeMs >= test_GainReadyMs) && !stalled) ? 0xFFU : 0xEEU;

        if((test_Fault == TEST_GAIN_CHANGED) || (test_Fault == TEST_MUTED_GAIN))
        {
            *value &= 0xFEU;
        }
    }
    else if((test_Page == 0U) && (reg == 44U))
    {
        test_Registers[0][44] = 0U;
    }
    else if((test_Page == 0U) && (reg == 64U) && ((test_Fault == TEST_MUTE_CHANGED) || (test_Fault == TEST_MUTED_COMMAND)))
    {
        *value ^= 0x08U;
    }
    else if((test_Page == 1U) && ((reg == 40U) || (reg == 41U)))
    {
        if((test_TimeMs >= test_HeadphonesReadyMs) && (test_Fault != TEST_HEADPHONE_TIMEOUT))
        {
            *value |= 1U;
        }
    }
    else if((test_Page == 0U) && (reg == 65U) && (test_Fault == TEST_BAD_GAIN))
    {
        *value = 0U;
    }

    return 0;
}

static void test_checkCleared(const struct k_mem_slab *slab)
{
    assert(slab->owned == 0U);
    assert(slab->released == ((1U << slab->count) - 1U));

    for(size_t index = 0U; index < slab->count; ++index)
    {
        const size_t words = (slab->bytes / sizeof(int32_t));
        const int32_t *block = &slab->storage[index * words];

        assert(block[0] == TEST_FREE_LINK);

        for(size_t word = 1U; word < words; ++word)
        {
            assert(block[word] == 0);
        }
    }
}

static void test_checkIdle(void)
{
    test_checkCanWait();
    assert(test_Transactions == test_Takes);
    assert(test_Takes == test_Releases);
    assert(test_ClearBeforeFree == NULL);
    assert(test_ResetAsserted);
    assert(!test_Output.running && !test_Input.running);
    assert(!test_Output.pinsEnabled && !test_Input.pinsEnabled);
    assert(test_Output.configuration->mem_slab->owned == 0U);
    assert(test_Input.configuration->mem_slab->owned == 0U);

    if(test_ClearedBlocks != 0U)
    {
        test_checkCleared(test_Output.configuration->mem_slab);
        test_checkCleared(test_Input.configuration->mem_slab);
    }

    assert(pilot_stream_set_muted(false) < 0);
    assert(pilot_stream_stop() == 0);
}

static void test_checkPlayback(void)
{
    const uint8_t *digital = test_Registers[0];
    const unsigned int masterClock = (test_Output.configuration->frame_clk_freq * 256U);
    const unsigned int oversampling = (digital[13] * 256U + digital[14]);
    const unsigned int modulatorClock = (masterClock / (digital[11] & 127U) / (digital[12] & 127U));

    assert(test_Captured == 3U);
    assert(test_Page == 0U);
    assert((digital[4] == 0U) && (digital[5] == 0U));
    assert((digital[11] == 0x81U) && (digital[12] == 0x81U));
    assert((digital[27] == 0x30U) && (digital[60] == 1U));
    assert((oversampling == 256U) && ((oversampling % 8U) == 0U));
    assert(((digital[12] & 127U) * oversampling / 32U) >= 8U);
    assert((modulatorClock > 2800000U) && (modulatorClock < 6200000U));
    assert((modulatorClock / oversampling) == 16000U);
    assert((digital[63] == 0xD4U) && (digital[64] == 0x0CU));
    assert((digital[65] == 0xD0U) && (digital[66] == 0xD0U));
    assert(digital[116] == 0U);
    assert(test_Registers[1][32] == 0U);
    assert(test_Registers[1][44] == 0U);
    assert(test_Registers[3][16] == 0x84U);
    assert((masterClock / (test_Registers[3][16] & 127U)) == 1024000U);
}

static void test_normalCycle(void)
{
    int32_t mono[64] = {0};

    assert(pilot_stream_start() == 0);
    test_checkPlayback();
    assert(pilot_stream_start() == -EALREADY);
    assert(pilot_stream_initialize() == -EBUSY);
    assert(pilot_stream_receive(mono) == 0);

    for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
    {
        assert(mono[index] == 0);
        mono[index] = (index % 2U == 0U) ? INT32_MIN : 2147483392;
    }

    test_Registers[0][44] = 0x3CU;
    assert(pilot_stream_transmit(mono) == 0);
    assert(test_Registers[0][44] == 0U);

    for(size_t index = 0U; index < ARRAY_SIZE(test_LastOutput); ++index)
    {
        assert(test_LastOutput[index] == 0);
    }

    assert(pilot_stream_set_muted(false) == 0);
    assert(test_Registers[0][64] == 0U);
    const unsigned int unmutedAt = test_Transactions;
    (void)memset(test_StatusReads, 0, sizeof(test_StatusReads));

    for(size_t block = 0U; block < 2000U; ++block)
    {
        int32_t captured[64];

        assert(pilot_stream_set_muted(false) == 0);
        assert(pilot_stream_receive(captured) == 0);
        assert(pilot_stream_transmit(mono) == 0);

        for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
        {
            assert(test_LastOutput[2U * index] == mono[index]);
            assert(test_LastOutput[2U * index + 1U] == mono[index]);
        }
    }

    assert(test_Transactions == unmutedAt + 2000U);
    assert(test_StatusReads[37] == 500U);
    assert(test_StatusReads[38] == 500U);
    assert(test_StatusReads[44] == 500U);
    assert(test_StatusReads[64] == 500U);
    assert(pilot_stream_set_muted(true) == 0);
    assert(test_Registers[0][64] == 0x0CU);

    for(size_t frame = 0U; frame < 128U; ++frame)
    {
        test_InputFrames[2U * frame] = -4095;
        test_InputFrames[2U * frame + 1U] = INT32_MAX;
    }

    assert(pilot_stream_receive(mono) == 0);
    assert(pilot_stream_transmit(mono) == 0);
    assert(test_LastOutput[0] == 0);
    assert(pilot_stream_receive(mono) == 0);

    for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
    {
        assert(mono[index] == -4096);
    }

    assert(pilot_stream_stop() == 0);
    assert(test_Registers[0][11] == 1U);
    assert(test_Registers[0][12] == 1U);
    test_checkIdle();

    (void)memset(test_InputFrames, 0, sizeof(test_InputFrames));
    pilot_microphone_decimate(test_InputFrames, mono);

    for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
    {
        assert(mono[index] == 0);
    }

    assert(pilot_stream_start() == 0);
    assert(pilot_stream_receive(mono) == 0);

    for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
    {
        assert(mono[index] == 0);
    }

    assert(pilot_stream_stop() == 0);
    test_checkIdle();
}

static bool test_lockClip(void)
{
    assert(!test_ClipLocked && (test_ClearBeforeFree != NULL));
    ++test_ClipSelections;
    test_ClipLocked = test_ClipAvailable;
    return test_ClipLocked;
}

static void test_unlockClip(void)
{
    assert(test_ClipLocked);
    test_ClipLocked = false;
}

static void test_clipSelection(void)
{
    int32_t expected[64];
    int32_t mono[64];
    int32_t frames[3][256];

    for(size_t block = 0U; block < ARRAY_SIZE(frames); ++block)
    {
        for(size_t index = 0U; index < ARRAY_SIZE(frames[block]); ++index)
        {
            frames[block][index] = (int32_t)(794953U * (index + (59U * block))) - 169238923;
        }
        pilot_microphone_decimate(frames[block], expected);
    }

    assert(pilot_stream_initialize() == 0);
    assert(pilot_stream_start() == 0);
    const unsigned int transfers = test_Transactions;
    const int64_t started = test_TimeMs;
    for(size_t block = 0U; block < ARRAY_SIZE(frames); ++block)
    {
        const bool playback = (block < 2U);
        bool clipLocked = !playback;
        (void)memcpy(test_InputFrames, frames[block], sizeof(test_InputFrames));
        (void)memset(mono, 0x7F, sizeof(mono));
        test_NextClipAvailable = playback;

        assert(pilot_stream_receive_selected(mono, &clipLocked, test_lockClip, test_unlockClip) == 0);
        assert(clipLocked == playback && test_ClipLocked == playback);
        if(playback)
        {
            for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
            {
                assert(mono[index] == INT32_C(0x7F7F7F7F));
            }
            test_unlockClip();
        }
        else
        {
            assert(memcmp(mono, expected, sizeof(mono)) == 0);
        }
        assert(test_ClearBeforeFree == NULL);
        assert(pilot_stream_transmit(mono) == 0);
        for(size_t index = 0U; index < ARRAY_SIZE(test_LastOutput); ++index)
        {
            assert(test_LastOutput[index] == 0);
        }
    }
    assert(test_TimeMs == started + 12);
    assert(test_ClipSelections == ARRAY_SIZE(frames));
    assert(test_Transactions == transfers + 3U);
    assert(pilot_stream_stop() == 0);
    test_checkIdle();
}

static int test_transferBlocks(size_t count)
{
    int result = 0;
    int32_t captured[64] = {0};
    const int32_t output[64] = {INT32_MIN, 256, -256, 4096};

    for(size_t block = 0U; (block < count) && (result == 0); ++block)
    {
        result = pilot_stream_receive(captured);

        if(result == 0)
        {
            result = pilot_stream_transmit(output);
        }
    }

    return result;
}

static int test_transactionCycle(void)
{
    int result = pilot_stream_start();

    if(result == 0)
    {
        result = pilot_stream_set_muted(false);
    }

    if(result == 0)
    {
        result = test_transferBlocks(8U);
    }

    if(result == 0)
    {
        result = pilot_stream_set_muted(true);
    }

    if(result == 0)
    {
        result = test_transferBlocks(8U);
    }

    if(result == 0)
    {
        result = pilot_stream_stop();
    }

    return result;
}

static void test_checkLockout(void)
{
    const unsigned int attempts = test_Takes;
    const unsigned int releaseEdges = test_ReleaseEdges;
    int32_t mono[64];

    test_checkCanWait();
    assert(test_ClearBeforeFree == NULL);
    assert(test_Takes == test_Releases + ((test_RejectAt != 0U) ? 1U : 0U));
    assert(!test_Input.running && !test_Output.running);
    assert(!test_Input.pinsEnabled && !test_Output.pinsEnabled);

    if((test_Fault == TEST_INHIBIT_IDLE) || (test_Fault == TEST_INHIBIT_INITIALIZING))
    {
        assert(test_ClearedBlocks == 0U);
        assert(test_Input.configuration->mem_slab->owned == 0U);
        assert((test_Output.configuration == NULL) || (test_Output.configuration->mem_slab->owned == 0U));
        assert(test_Takes == 0U);
    }
    else if(test_Input.configuration != NULL)
    {
        const struct k_mem_slab *input = test_Input.configuration->mem_slab;

        if(test_Fault == TEST_LOST_BLOCK)
        {
            assert((input->owned != 0U) && (*test_LostBlock == 123456));
        }
        else if(test_Fault == TEST_DROP)
        {
            assert((input->owned != 0U) && (test_Input.count != 0U));
            assert(test_checksum(test_Input.waiting[0], input->bytes) == test_Input.checksums[0]);
        }
        else
        {
            assert(input->owned == 0U);
        }

        test_checkCleared(test_Output.configuration->mem_slab);

        if((test_Fault != TEST_STOP) && (test_Fault != TEST_LOST_BLOCK) && (test_Fault != TEST_DROP) && (test_Fault != TEST_CLEAR_FAILURE))
        {
            test_checkCleared(input);
        }
    }

    test_Fault = TEST_OK;
    (void)memset(mono, 0x7F, sizeof(mono));
    assert(pilot_stream_initialize() == -EIO);
    assert(test_ResetAsserted);
    assert(pilot_stream_start() == -EIO);
    assert(pilot_stream_set_muted(false) < 0);
    assert(pilot_stream_receive(mono) < 0);
    assert(pilot_stream_transmit(mono) < 0);
    assert(pilot_stream_stop() == -EIO);
    assert(pilot_stream_stop() == -EIO);
    assert(pilot_stream_inhibit() == 0);
    assert(pilot_stream_inhibit() == 0);
    assert(test_ResetAsserted && (test_ReleaseEdges == releaseEdges));
    assert(test_Takes == attempts);

    for(size_t index = 0U; index < ARRAY_SIZE(mono); ++index)
    {
        assert(mono[index] == 0);
    }
}

static void test_injectTransaction(const char *kind, unsigned int position)
{
    assert(position != 0U);
    assert(pilot_stream_initialize() == 0);

    if(strcmp(kind, "nack") == 0)
    {
        test_NackAt = position;
        assert(test_transactionCycle() == -ENXIO);
        assert(test_Transactions == position);
    }
    else
    {
        assert(strcmp(kind, "busy") == 0);
        test_RejectAt = position;
        assert(test_transactionCycle() == -EBUSY);
        assert(test_Transactions == position - 1U);
    }

    assert(test_Takes == position);
    assert(test_ResetAsserted);
    test_checkLockout();
}

static void test_gpioFailure(enum test_fault fault)
{
    test_Fault = fault;
    assert(pilot_stream_initialize() < 0);
    assert((test_ReadyChecks == 0U) && (test_Parked == 0U));
    assert((test_Takes == 0U) && (test_ReleaseEdges == 0U));
    assert((test_Input.configuration == NULL) && (test_Output.configuration == NULL));
}

static void test_startFailure(enum test_fault fault)
{
    assert(pilot_stream_initialize() == 0);
    test_Fault = fault;
    const int64_t startMs = test_TimeMs;
    const int error = pilot_stream_start();

    assert((test_TimeMs - startMs) < 3100);
    assert(test_ResetAsserted);

    if((fault == TEST_HEADPHONE_TIMEOUT) || (fault == TEST_DAC_TIMEOUT) || (fault == TEST_START_GAIN_TIMEOUT))
    {
        assert(error == -ETIMEDOUT);
    }
    else
    {
        assert(error < 0);
    }

    if(fault == TEST_STICKY_START)
    {
        assert((test_Registers[0][44] == 0U) && (test_Registers[0][63] == 0U));
    }
}

static void test_startPlaying(void)
{
    assert(pilot_stream_initialize() == 0);
    assert(pilot_stream_start() == 0);
    assert(pilot_stream_set_muted(false) == 0);
    assert(test_transferBlocks(12U) == 0);
}

static void test_transferFailure(enum test_fault fault)
{
    int32_t mono[64] = {INT32_MIN, INT32_MAX};

    test_startPlaying();
    test_Fault = fault;

    if((fault == TEST_MALFORMED_SIZE) || (fault == TEST_OVERSIZED) || (fault == TEST_NULL_BLOCK) || (fault == TEST_READ))
    {
        bool clipLocked = true;
        test_ClipAvailable = true;
        test_NextClipAvailable = true;
        (void)memset(test_InputFrames, 0x5C, sizeof(test_InputFrames));
        assert(pilot_stream_receive_selected(mono, &clipLocked, test_lockClip, test_unlockClip) < 0);
        assert(!clipLocked && !test_ClipLocked && (test_ClipSelections == 0U));
        assert((mono[0] == 0) && (mono[1] == 0));
    }
    else if(fault == TEST_NULL_RX)
    {
        assert(pilot_stream_receive(NULL) == -EINVAL);
    }
    else if(fault == TEST_NULL_TX)
    {
        assert(pilot_stream_transmit(NULL) == -EINVAL);
    }
    else
    {
        assert(pilot_stream_transmit(mono) == -EAGAIN);
    }

    assert(test_ResetAsserted);
}

static void test_unmuteFailure(enum test_fault fault)
{
    assert(pilot_stream_initialize() == 0);
    assert(pilot_stream_start() == 0);
    test_Fault = fault;

    if(fault == TEST_STICKY_UNMUTE)
    {
        test_Registers[0][44] = 0x40U;
    }

    const unsigned int transfers = test_Transactions;
    const int result = pilot_stream_set_muted(false);

    if((fault == TEST_DELAYED_UNMUTE) || (fault == TEST_STALE_BUS_WAIT))
    {
        assert(result == -ETIMEDOUT);
        assert(test_Transactions == transfers + ((fault == TEST_DELAYED_UNMUTE) ? 1U : 0U));
    }
    else
    {
        assert(result == -EIO);
    }

    assert(test_Registers[0][64] == 0x0CU);
    assert(test_Registers[0][44] == 0U);
    assert(test_ResetAsserted);
}

static void test_stopFailure(enum test_fault fault)
{
    test_startPlaying();
    test_Fault = fault;

    if(fault == TEST_STICKY_STOP)
    {
        test_Registers[0][44] = 0x80U;
    }

    const int64_t startMs = test_TimeMs;
    assert(pilot_stream_stop() < 0);
    assert((test_TimeMs - startMs) < 550);
    assert(test_Registers[0][44] == 0U);
    assert(test_ResetAsserted);
}

static void test_statusFailure(enum test_fault fault)
{
    const bool muted = ((fault == TEST_MUTED_SHORT) || (fault == TEST_MUTED_GAIN) || (fault == TEST_MUTED_COMMAND));
    size_t phase = 0U;

    assert(pilot_stream_initialize() == 0);
    assert(pilot_stream_start() == 0);

    if(!muted)
    {
        assert(pilot_stream_set_muted(false) == 0);
    }

    /* Inject just after the affected register is read, the longest interval to the next check. */
    if((fault == TEST_LEFT_SHORT) || (fault == TEST_RIGHT_SHORT) || (fault == TEST_MUTED_SHORT))
    {
        phase = 1U;
    }
    else if((fault == TEST_MISSING_DAC) || (fault == TEST_MISSING_HEADPHONE) || (fault == TEST_SPEAKER_ON))
    {
        phase = 2U;
    }
    else if((fault == TEST_GAIN_CHANGED) || (fault == TEST_MUTED_GAIN))
    {
        phase = 3U;
    }
    else
    {
        phase = 0U;
    }

    assert(test_transferBlocks(12U + phase) == 0);
    test_Fault = fault;

    if((fault == TEST_LEFT_SHORT) || (fault == TEST_MUTED_SHORT))
    {
        test_Registers[0][44] = 0x80U;
    }
    else if(fault == TEST_RIGHT_SHORT)
    {
        test_Registers[0][44] = 0x40U;
    }
    else if(fault == TEST_STALE)
    {
        test_TimeMs += 48;
    }
    else
    {
        /* The mock supplies the fault on the next read of the affected register. */
    }

    const int64_t startMs = test_TimeMs;
    const unsigned int attempts = test_Takes;
    const int result = test_transferBlocks(4U);

    if((fault == TEST_STATUS_DELAY) || (fault == TEST_STALE))
    {
        assert(result == -ETIMEDOUT);
        assert(test_Takes == attempts + ((fault == TEST_STATUS_DELAY) ? 1U : 0U));
    }
    else
    {
        assert(result == -EIO);
        assert((test_ResetMs - startMs) == 16);
    }

    assert(test_Registers[0][44] == 0U);
    assert(test_ResetAsserted);
}

static void test_gainTimeout(enum test_fault fault)
{
    assert(pilot_stream_initialize() == 0);
    assert(pilot_stream_start() == 0);

    if(fault == TEST_MUTE_RAMP)
    {
        assert(pilot_stream_set_muted(false) == 0);
        assert(test_transferBlocks(12U) == 0);
    }

    test_Fault = fault;
    const int64_t startMs = test_TimeMs;
    bool muted = (fault == TEST_MUTE_RAMP);
    int result = pilot_stream_set_muted(muted);

    assert(result == 0);

    for(unsigned int block = 0U; (block < 21U) && (result == 0); ++block)
    {
        result = test_transferBlocks(1U);

        if((result == 0) && (fault == TEST_REPEATED_RAMP))
        {
            muted = !muted;
            result = pilot_stream_set_muted(muted);
        }
    }

    assert(result == -ETIMEDOUT);
    assert(test_ResetAsserted);
    assert(test_ResetMs - startMs == 80);
    assert(test_TimeMs - startMs == 88);
}

static void test_competingInhibit(enum test_fault fault)
{
    int32_t mono[64] = {INT32_MIN, INT32_MAX};

    if(fault == TEST_INHIBIT_UNINITIALIZED)
    {
        test_Fault = fault;
        test_interrupt(fault);
        assert(pilot_stream_initialize() == -EIO);
        assert((test_ReadyChecks == 0U) && (test_Parked == 0U));
    }
    else if(fault == TEST_INHIBIT_INITIALIZING)
    {
        test_Fault = fault;
        assert(pilot_stream_initialize() == -EIO);
        assert((test_ReleaseEdges == 0U) && (test_Output.configuration == NULL));
    }
    else if(fault == TEST_INHIBIT_IDLE)
    {
        assert(pilot_stream_initialize() == 0);
        test_Fault = fault;
        test_interrupt(fault);
        assert(pilot_stream_start() == -EIO);
    }
    else if((fault == TEST_INHIBIT_PREPARE) || (fault == TEST_INHIBIT_RELEASE) || (fault == TEST_INHIBIT_CHARGE))
    {
        assert(pilot_stream_initialize() == 0);
        test_Fault = fault;
        assert(pilot_stream_start() == -EIO);
        assert(test_ReleaseEdges == ((fault == TEST_INHIBIT_PREPARE) ? 0U : 1U));

        if(fault != TEST_INHIBIT_CHARGE)
        {
            assert(test_Takes == 0U);
        }
    }
    else if(fault == TEST_INHIBIT_MUTED)
    {
        assert(pilot_stream_initialize() == 0);
        assert(pilot_stream_start() == 0);
        test_Fault = fault;
        test_interrupt(fault);
        assert(pilot_stream_set_muted(true) == -EIO);
    }
    else
    {
        test_startPlaying();
        test_Fault = fault;
        const unsigned int transfers = test_Transactions;

        if(fault == TEST_INHIBIT_PLAYING)
        {
            test_interrupt(fault);
            assert(pilot_stream_set_muted(false) == -EIO);
        }
        else if(fault == TEST_INHIBIT_READ)
        {
            assert(pilot_stream_receive(mono) == -EIO);
            assert((mono[0] == 0) && (mono[1] == 0));
        }
        else if(fault == TEST_INHIBIT_SHUTDOWN)
        {
            assert(pilot_stream_stop() == -EIO);
        }
        else if(fault == TEST_INHIBIT_GPIO_ERROR)
        {
            assert(pilot_stream_inhibit() == -EIO);
            test_Fault = TEST_OK;
            assert(pilot_stream_start() == -EIO);
            assert(test_ResetAsserted);
            test_beginInhibit();
            test_finishInhibit();
            assert(pilot_stream_stop() == -EIO);
        }
        else
        {
            assert(pilot_stream_transmit(mono) == -EIO);
        }

        const bool inFlight = ((fault == TEST_INHIBIT_ALLOCATION) || (fault == TEST_INHIBIT_WRITE) || (fault == TEST_INHIBIT_TRANSFER));
        assert(test_Transactions == transfers + (inFlight ? 1U : 0U));
    }

    assert(test_InhibitCompleted && test_ResetAsserted);
}

static void test_selectedInhibit(void)
{
    int32_t mono[64] = {INT32_MIN, INT32_MAX};
    bool clipLocked = true;

    test_startPlaying();
    test_NextClipAvailable = true;
    test_Fault = TEST_INHIBIT_READ;
    assert(pilot_stream_receive_selected(mono, &clipLocked, test_lockClip, test_unlockClip) == -EIO);
    assert(!clipLocked && !test_ClipLocked);
    assert(test_ClipSelections == 1U);
    assert((mono[0] == 0) && (mono[1] == 0));
    assert(test_InhibitCompleted);
    test_checkLockout();
}

struct test_case
{
    const char *name;
    enum test_fault fault;
    void (*run)(enum test_fault fault);
};

#define TEST_CASE(function, fault) {#fault, fault, function}

static const struct test_case test_Cases[] = {
    TEST_CASE(test_gpioFailure, TEST_RESET_NOT_READY),
    TEST_CASE(test_gpioFailure, TEST_PRELOAD),
    TEST_CASE(test_gpioFailure, TEST_RESET_CONFIGURE),
    TEST_CASE(test_startFailure, TEST_RESET_RELEASE),
    TEST_CASE(test_startFailure, TEST_PIN_ROUTING),
    TEST_CASE(test_startFailure, TEST_START_TX),
    TEST_CASE(test_startFailure, TEST_START_RX),
    TEST_CASE(test_startFailure, TEST_BAD_GAIN),
    TEST_CASE(test_startFailure, TEST_HEADPHONE_TIMEOUT),
    TEST_CASE(test_startFailure, TEST_DAC_TIMEOUT),
    TEST_CASE(test_startFailure, TEST_START_GAIN_TIMEOUT),
    TEST_CASE(test_startFailure, TEST_STICKY_START),
    TEST_CASE(test_transferFailure, TEST_MALFORMED_SIZE),
    TEST_CASE(test_transferFailure, TEST_OVERSIZED),
    TEST_CASE(test_transferFailure, TEST_NULL_BLOCK),
    TEST_CASE(test_transferFailure, TEST_WRITE),
    TEST_CASE(test_transferFailure, TEST_ALLOCATION_TIMEOUT),
    TEST_CASE(test_transferFailure, TEST_READ),
    TEST_CASE(test_transferFailure, TEST_NULL_RX),
    TEST_CASE(test_transferFailure, TEST_NULL_TX),
    TEST_CASE(test_unmuteFailure, TEST_SHORT),
    TEST_CASE(test_unmuteFailure, TEST_STICKY_UNMUTE),
    TEST_CASE(test_unmuteFailure, TEST_DELAYED_UNMUTE),
    TEST_CASE(test_unmuteFailure, TEST_STALE_BUS_WAIT),
    TEST_CASE(test_stopFailure, TEST_MUTE_TIMEOUT),
    TEST_CASE(test_stopFailure, TEST_SHUTDOWN_TIMEOUT),
    TEST_CASE(test_stopFailure, TEST_STICKY_STOP),
    TEST_CASE(test_stopFailure, TEST_STICKY_SHUTDOWN),
    TEST_CASE(test_stopFailure, TEST_RESET_ASSERT),
    TEST_CASE(test_stopFailure, TEST_STOP),
    TEST_CASE(test_stopFailure, TEST_DROP),
    TEST_CASE(test_stopFailure, TEST_LOST_BLOCK),
    TEST_CASE(test_stopFailure, TEST_CLEAR_FAILURE),
    TEST_CASE(test_statusFailure, TEST_LEFT_SHORT),
    TEST_CASE(test_statusFailure, TEST_RIGHT_SHORT),
    TEST_CASE(test_statusFailure, TEST_MISSING_DAC),
    TEST_CASE(test_statusFailure, TEST_MISSING_HEADPHONE),
    TEST_CASE(test_statusFailure, TEST_SPEAKER_ON),
    TEST_CASE(test_statusFailure, TEST_GAIN_CHANGED),
    TEST_CASE(test_statusFailure, TEST_MUTE_CHANGED),
    TEST_CASE(test_statusFailure, TEST_MUTED_SHORT),
    TEST_CASE(test_statusFailure, TEST_MUTED_GAIN),
    TEST_CASE(test_statusFailure, TEST_MUTED_COMMAND),
    TEST_CASE(test_statusFailure, TEST_STATUS_DELAY),
    TEST_CASE(test_statusFailure, TEST_STALE),
    TEST_CASE(test_gainTimeout, TEST_MUTE_RAMP),
    TEST_CASE(test_gainTimeout, TEST_UNMUTE_RAMP),
    TEST_CASE(test_gainTimeout, TEST_REPEATED_RAMP),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_UNINITIALIZED),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_INITIALIZING),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_IDLE),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_PREPARE),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_RELEASE),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_BUS_WAIT),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_TRANSFER),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_CHARGE),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_MUTED),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_PLAYING),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_READ),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_ALLOCATION),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_WRITE),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_SHUTDOWN),
    TEST_CASE(test_competingInhibit, TEST_INHIBIT_GPIO_ERROR),
};

static unsigned int test_Permissions;

static bool test_permitted(void)
{
    if(test_Permissions == 0U)
    {
        return false;
    }
    --test_Permissions;
    return true;
}

static void test_revokedStart(void)
{
    assert(pilot_stream_initialize() == 0);
    for(unsigned int delay = 0U; delay <= 2U; ++delay)
    {
        test_Permissions = delay;
        test_Captured = 147U;
        assert(pilot_stream_start_guarded(test_permitted) == -ECANCELED);
        if(delay == 0U)
        {
            assert(test_Captured == 147U);
        }
        test_checkIdle();
    }
    assert(pilot_stream_start() == 0);
    assert(pilot_stream_stop() == 0);
    test_checkIdle();
    (void)puts("Withdrawal before RX, during warm-up and clean restart passed.");
}

int main(int argc, char **argv)
{
    if(argc == 1)
    {
        assert(pilot_stream_start() < 0);
        test_Fault = TEST_MISSING_BUS;
        assert(pilot_stream_initialize() == -ENODEV);
        assert(test_ResetAsserted);
        test_Fault = TEST_CONFIGURE;
        assert(pilot_stream_initialize() == -ENOTSUP);
        test_Fault = TEST_OK;
        assert(pilot_stream_initialize() == 0);
        test_checkIdle();
        test_normalCycle();
        (void)puts("Stream configuration, pacing, 2000 supervised blocks, mute, power, clearing and restart passed.");
    }
    else if((argc == 2) && (strcmp(argv[1], "revoked") == 0))
    {
        test_revokedStart();
    }
    else if((argc == 2) && (strcmp(argv[1], "clip-selection") == 0))
    {
        test_clipSelection();
        (void)puts("Clip selection during RX, resumed microphone history, pacing and mute passed.");
    }
    else if((argc == 2) && (strcmp(argv[1], "selected-inhibit") == 0))
    {
        test_selectedInhibit();
        (void)puts("Inhibit during selected RX released the source lock before shutdown.");
    }
    else if((argc == 2) && (strcmp(argv[1], "list") == 0))
    {
        for(size_t index = 0U; index < ARRAY_SIZE(test_Cases); ++index)
        {
            (void)puts(test_Cases[index].name);
        }
    }
    else if((argc == 2) && (strcmp(argv[1], "count") == 0))
    {
        assert(pilot_stream_initialize() == 0);
        assert(test_transactionCycle() == 0);
        test_checkIdle();
        (void)printf("%u\n", test_Transactions);
    }
    else if(argc == 3)
    {
        test_injectTransaction(argv[1], (unsigned int)strtoul(argv[2], NULL, 10));
    }
    else
    {
        size_t index = 0U;

        while((index < ARRAY_SIZE(test_Cases)) && (strcmp(argv[1], test_Cases[index].name) != 0))
        {
            ++index;
        }

        assert(index < ARRAY_SIZE(test_Cases));
        test_Cases[index].run(test_Cases[index].fault);
        test_checkLockout();
    }

    return 0;
}
