#ifndef SIMULATION_KERNEL_H
#define SIMULATION_KERNEL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define BIT(number)       (1U << (number))
#define ARRAY_SIZE(array) (sizeof(array) / sizeof((array)[0]))
#define ARG_UNUSED(value) ((void)(value))
#define __unused          __attribute__((__unused__))

#define NSEC_PER_USEC 1000U
#define NSEC_PER_MSEC 1000000U
#define USEC_PER_MSEC 1000U
#define USEC_PER_SEC  1000000U
#define NSEC_PER_SEC  1000000000U

typedef struct
{
    int64_t ticks;
} k_timeout_t;

typedef struct
{
    uint64_t tick;
} k_timepoint_t;

#define K_MSEC(milliseconds)        ((k_timeout_t){(milliseconds)})
#define K_SECONDS(seconds)          K_MSEC((int64_t)(seconds) * 1000)
#define K_NO_WAIT                   K_MSEC(0)
#define K_FOREVER                   K_MSEC(-1)
#define K_TIMEOUT_EQ(first, second) ((first).ticks == (second).ticks)

static inline k_timeout_t simulation_absoluteTimeout(uint64_t tick)
{
    const uint64_t maximumTick = (uint64_t)(INT64_MAX - 1);

    return K_MSEC(-2 - (int64_t)((tick < maximumTick) ? tick : maximumTick));
}

#define K_TIMEOUT_ABS_TICKS(tick) simulation_absoluteTimeout(tick)

static inline int sys_timepoint_cmp(k_timepoint_t first, k_timepoint_t second)
{
    return ((first.tick > second.tick) - (first.tick < second.tick));
}

static inline k_timepoint_t simulation_calculateTimepoint(k_timeout_t timeout, uint64_t now)
{
    k_timepoint_t timepoint = {.tick = 0U};

    if(K_TIMEOUT_EQ(timeout, K_FOREVER))
    {
        timepoint.tick = UINT64_MAX;
    }
    else if(timeout.ticks < 0)
    {
        timepoint.tick = (uint64_t)(-2 - timeout.ticks);
    }
    else if(timeout.ticks > 0)
    {
        /* One tick is one simulated millisecond; the model has no fractional ticks. */
        timepoint.tick = now + (uint64_t)timeout.ticks;
    }
    else
    {
        /* A no-wait timepoint always compares as expired. */
    }

    return timepoint;
}

static inline k_timeout_t simulation_remainingTimeout(k_timepoint_t timepoint, uint64_t now)
{
    k_timeout_t timeout = K_NO_WAIT;

    if(timepoint.tick == UINT64_MAX)
    {
        timeout = K_FOREVER;
    }
    else if(timepoint.tick > now)
    {
        timeout = K_MSEC((int64_t)(timepoint.tick - now));
    }
    else
    {
        /* The deadline has passed. */
    }

    return timeout;
}

struct k_thread
{
    int unused;
};

struct k_spinlock
{
    int unused;
};

typedef int k_spinlock_key_t;

struct k_sem
{
    unsigned count;
    unsigned limit;
};

#define K_SEM_DEFINE(name, initial, maximum) struct k_sem name = {initial, maximum}
#define K_THREAD_STACK_DEFINE(name, size)    char name[size]
#define K_THREAD_STACK_SIZEOF(name)          sizeof(name)
typedef void (*simulation_entry)(void *, void *, void *);
struct k_thread *k_thread_create(struct k_thread *, char *, size_t, simulation_entry, void *, void *, void *, int, uint32_t, k_timeout_t);
int k_thread_name_set(struct k_thread *, const char *);
void k_thread_start(struct k_thread *);
int k_sem_take(struct k_sem *, k_timeout_t);
void k_sem_give(struct k_sem *);
k_spinlock_key_t k_spin_lock(struct k_spinlock *);
void k_spin_unlock(struct k_spinlock *, k_spinlock_key_t);
int k_sleep(k_timeout_t);
k_timepoint_t sys_timepoint_calc(k_timeout_t);
bool sys_timepoint_expired(k_timepoint_t);
k_timeout_t sys_timepoint_timeout(k_timepoint_t);

struct k_mutex
{
    int unused;
};

#define K_MUTEX_DEFINE(name) struct k_mutex name
int k_mutex_lock(struct k_mutex *, k_timeout_t);
int k_mutex_unlock(struct k_mutex *);
void k_sem_reset(struct k_sem *);

struct k_event
{
    uint32_t events;
};

#define K_EVENT_DEFINE(name) struct k_event name
uint32_t k_event_wait(struct k_event *, uint32_t, bool, k_timeout_t);
uint32_t k_event_test(struct k_event *, uint32_t);
uint32_t k_event_post(struct k_event *, uint32_t);
uint32_t k_event_clear(struct k_event *, uint32_t);
struct k_work;
typedef void (*k_work_handler_t)(struct k_work *);

struct k_work
{
    k_work_handler_t handler;
};

struct k_work_q
{
    int unused;
};

struct k_work_queue_config
{
    const char *name;
};

void k_work_init(struct k_work *, k_work_handler_t);
void k_work_queue_start(struct k_work_q *, char *, size_t, int, const struct k_work_queue_config *);
int k_work_submit_to_queue(struct k_work_q *, struct k_work *);
int k_work_busy_get(const struct k_work *);
int64_t k_uptime_ticks(void);
uint64_t k_ticks_to_us_floor64(uint64_t);

typedef int atomic_t;

static inline int atomic_get(const atomic_t *value)
{
    return *value;
}

static inline void atomic_set(atomic_t *destination, int value)
{
    *destination = value;
}

typedef int atomic_val_t;
#define ATOMIC_INIT(value) (value)

int64_t k_uptime_get(void);
uint32_t k_cycle_get_32(void);
uint32_t k_cyc_to_us_ceil32(uint32_t cycles);

struct k_msgq
{
    size_t messageSize;
    uint32_t maximumMessages;
    uint32_t usedMessages;
    uint32_t readIndex;
    char *buffer;
};

#define K_MSGQ_DEFINE(name, size, length, alignment) \
    static char name##_buffer[(size) * (length)];    \
    struct k_msgq name = {(size), (length), 0U, 0U, name##_buffer}
int k_msgq_put(struct k_msgq *, const void *, k_timeout_t);
int k_msgq_get(struct k_msgq *, void *, k_timeout_t);
uint32_t k_msgq_num_free_get(struct k_msgq *);

struct k_poll_signal
{
    unsigned int signaled;
    int result;
};

#define K_POLL_SIGNAL_INITIALIZER(name) {0U, 0}
#define K_POLL_TYPE_SIGNAL              1
#define K_POLL_TYPE_MSGQ_DATA_AVAILABLE 2
#define K_POLL_MODE_NOTIFY_ONLY         0
#define K_POLL_STATE_NOT_READY          0

struct k_poll_event
{
    int type;
    int mode;
    void *object;
    int tag;
    int state;
};

#define K_POLL_EVENT_STATIC_INITIALIZER(eventType, eventMode, eventObject, eventTag) {(eventType), (eventMode), (eventObject), (eventTag), K_POLL_STATE_NOT_READY}
int k_poll(struct k_poll_event *, int, k_timeout_t);
int k_poll_signal_raise(struct k_poll_signal *, int);
void k_poll_signal_check(struct k_poll_signal *, unsigned int *, int *);
void k_poll_signal_reset(struct k_poll_signal *);
#endif
