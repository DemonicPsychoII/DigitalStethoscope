#ifndef MOCK_ZEPHYR_H
#define MOCK_ZEPHYR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define CONFIG_I2S_ESP32_RX_BLOCK_COUNT   3
#define CONFIG_I2S_ESP32_TX_BLOCK_COUNT   4
#define ARRAY_SIZE(array)                 (sizeof(array) / sizeof((array)[0]))
#define BUILD_ASSERT(expression, message) _Static_assert(expression, message)
#define K_MSEC(value)                     (value)
#define K_NO_WAIT                         0U
#define MIN(left, right)                  ((left) < (right) ? (left) : (right))
#define MAX(left, right)                  ((left) > (right) ? (left) : (right))
#define DT_NODELABEL(label)               TEST_##label
#define DEVICE_DT_GET(node)               (&test_Devices[node])
/* clang-format off */
#define DT_FOREACH_PROP_ELEM_SEP(node, property, function, separator) {4, NULL}, {5, NULL}, {8, NULL}, {40, NULL}, {41, NULL}, {42, NULL}
/* clang-format on */
#define DT_GPIO_CTLR(node, property)     TEST_gpio1
#define DT_GPIO_PIN(node, property)      13U
#define DT_GPIO_FLAGS(node, property)    GPIO_ACTIVE_LOW
#define DT_SAME_NODE(left, right)        ((left) == (right))
#define GPIO_DT_SPEC_GET(node, property) {13U, DEVICE_DT_GET(TEST_gpio1)}
#define GPIO_ACTIVE_LOW                  1U
#define GPIO_OUTPUT_ACTIVE               1U
#define GPIO_OUTPUT_LOW                  2U
#define PINCTRL_DT_DEFINE(node)          _Static_assert((node) < 2, "Unexpected pin controller")
#define PINCTRL_DT_DEV_CONFIG_GET(node)  DEVICE_DT_GET(node)
#define PINCTRL_STATE_DEFAULT            0U
#define I2S_FMT_DATA_FORMAT_I2S          1U
#define I2S_OPT_FRAME_CLK_CONTROLLER     0U
#define I2S_OPT_BIT_CLK_CONTROLLER       0U

enum test_device
{
    TEST_i2s0,
    TEST_i2s1,
    TEST_i2c0,
    TEST_gpio1
};

struct device
{
    enum test_device identity;
};

extern const struct device test_Devices[4];

struct gpio_dt_spec
{
    unsigned int pin;
    const struct device *port;
};

struct k_spinlock
{
    bool held;
};

typedef unsigned int k_spinlock_key_t;
k_spinlock_key_t k_spin_lock(struct k_spinlock *lock);
void k_spin_unlock(struct k_spinlock *lock, k_spinlock_key_t key);

enum i2s_dir
{
    I2S_DIR_RX,
    I2S_DIR_TX
};

enum i2s_trigger_cmd
{
    I2S_TRIGGER_START,
    I2S_TRIGGER_STOP,
    I2S_TRIGGER_DROP
};

struct k_mem_slab
{
    int32_t *storage;
    size_t bytes;
    unsigned int count;
    unsigned int owned;
    unsigned int released;
};

#define K_MEM_SLAB_DEFINE_STATIC(name, bytes, count, alignment)         \
    static int32_t name##_Storage[(bytes) * (count) / sizeof(int32_t)]; \
    static struct k_mem_slab name = {name##_Storage, (bytes), (count), 0U, 0U}

struct i2s_config
{
    uint8_t word_size;
    uint8_t channels;
    uint8_t format;
    uint8_t options;
    uint32_t frame_clk_freq;
    struct k_mem_slab *mem_slab;
    size_t block_size;
    int32_t timeout;
};

bool device_is_ready(const struct device *device);
int64_t k_uptime_get(void);
int32_t k_msleep(int32_t delayMs);
int k_mem_slab_alloc(struct k_mem_slab *slab, void **block, uint32_t timeoutMs);
void k_mem_slab_free(struct k_mem_slab *slab, void *block);
uint32_t k_mem_slab_num_used_get(struct k_mem_slab *slab);
bool gpio_is_ready_dt(const struct gpio_dt_spec *pin);
int gpio_pin_set_raw(const struct device *port, unsigned int pin, int value);
int gpio_pin_configure_dt(const struct gpio_dt_spec *pin, unsigned int mode);
int pinctrl_apply_state(const struct device *device, unsigned int state);
int i2s_configure(const struct device *device, enum i2s_dir direction, const struct i2s_config *configuration);
int i2s_trigger(const struct device *device, enum i2s_dir direction, enum i2s_trigger_cmd command);
int i2s_write(const struct device *device, void *block, size_t size);
int i2s_read(const struct device *device, void **block, size_t *size);
int i2c_write(const struct device *device, const uint8_t *bytes, uint32_t count, uint16_t address);
int i2c_write_read(const struct device *device, uint16_t address, const void *command, size_t length, void *response, size_t count);

#endif
