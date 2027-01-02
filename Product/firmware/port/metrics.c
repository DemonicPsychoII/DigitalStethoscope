#include "metrics.h"
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#if !defined(CONFIG_SCHED_THREAD_USAGE_AUTO_ENABLE) || !defined(CONFIG_SCHED_THREAD_USAGE) || \
    defined(CONFIG_THREAD_RUNTIME_STATS_USE_TIMING_FUNCTIONS)
#error "Use the Zephyr cycle counter with automatic per-thread accounting"
#endif

struct interval {
    unsigned streams, blocks, frames, changes, bytes;
    uint32_t longest_audio_gap_us, longest_draw_ms;
    unsigned faults, updates, audio_over, worker_over, latency_over;
    uint32_t audio_us, worker_us, latency_us;
};

static struct interval interval;
static struct k_spinlock guard;
static bool have_previous_block;
static uint32_t previous_block;

uint32_t timing_cycle(void)
{
    return k_cycle_get_32();
}

uint64_t timing_processor(void)
{
    k_thread_runtime_stats_t statistics;
    return k_thread_runtime_stats_get(k_current_get(), &statistics) == 0 ?
        statistics.execution_cycles : UINT64_MAX;
}

static uint32_t processor_duration(uint64_t start)
{
    uint64_t end = timing_processor();
    if (start == UINT64_MAX || end == UINT64_MAX || end <= start || end - start > UINT32_MAX) {
        return UINT32_MAX;
    }
    return k_cyc_to_us_ceil32((uint32_t)(end - start));
}

void timing_audio_start(void)
{
    k_spinlock_key_t key = k_spin_lock(&guard);
    ++interval.streams;
    have_previous_block = false;
    k_spin_unlock(&guard, key);
}

void timing_audio_block(uint64_t start)
{
    uint32_t now = k_cycle_get_32();
    uint32_t duration = processor_duration(start);
    k_spinlock_key_t key = k_spin_lock(&guard);
    if (have_previous_block) {
        uint32_t gap = k_cyc_to_us_ceil32(now - previous_block);
        interval.longest_audio_gap_us = MAX(interval.longest_audio_gap_us, gap);
    }
    previous_block = now;
    have_previous_block = true;
    ++interval.blocks;
    interval.audio_us = MAX(interval.audio_us, duration);
    interval.audio_over += duration > 3000U;
    k_spin_unlock(&guard, key);
}

void timing_worker_update(uint64_t start, uint32_t signal)
{
    uint32_t latency = k_cyc_to_us_ceil32(k_cycle_get_32() - signal);
    uint32_t duration = processor_duration(start);
    k_spinlock_key_t key = k_spin_lock(&guard);
    ++interval.updates;
    interval.worker_us = MAX(interval.worker_us, duration);
    interval.latency_us = MAX(interval.latency_us, latency);
    interval.worker_over += duration > 4000U;
    interval.latency_over += latency > 100000U;
    k_spin_unlock(&guard, key);
}

void timing_display_frame(uint32_t duration_ms, unsigned bytes)
{
    k_spinlock_key_t key = k_spin_lock(&guard);
    ++interval.frames;
    if (bytes) {
        ++interval.changes;
        interval.bytes += bytes;
    }
    interval.longest_draw_ms = MAX(interval.longest_draw_ms, duration_ms);
    k_spin_unlock(&guard, key);
}

void timing_failed(void)
{
    k_spinlock_key_t key = k_spin_lock(&guard);
    ++interval.faults;
    k_spin_unlock(&guard, key);
}

/* Only permanent threads can be inspected after the kernel releases its list lock. */
static const char *const names[] = {
    "main", "supervisor_thread", "audio_thread", "estimator_thread", "display_thread",
    "sysworkq", "communication", "wifi_time_synchronization", "wifi_secure_connection",
    "wifi_service_stop"
};

static void find_permanent(const struct k_thread *thread, void *target)
{
    const struct k_thread **slots = target;
    for (unsigned index = 0; index < ARRAY_SIZE(names); ++index) {
        if (strcmp(thread->name, names[index]) == 0) {
            slots[index] = thread;
            break;
        }
    }
}

static void report_stack_space(unsigned sequence)
{
    const struct k_thread *threads[ARRAY_SIZE(names)] = {0};
    unsigned free_percent[ARRAY_SIZE(names)];
    k_thread_foreach(find_permanent, threads);
    for (unsigned index = 0; index < ARRAY_SIZE(names); ++index) {
        const struct k_thread *thread = threads[index];
        size_t unused;
        unsigned free = 101U;
        if (thread) {
            free = thread->stack_info.size && k_thread_stack_space_get(thread, &unused) == 0 ?
                (unsigned)(100U * unused / thread->stack_info.size) : 255U;
        }
        free_percent[index] = free;
    }
    printk("B117S,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n", sequence,
           free_percent[0], free_percent[1], free_percent[2], free_percent[3], free_percent[4],
           free_percent[5], free_percent[6], free_percent[7], free_percent[8], free_percent[9]);
}

static void report(void *first, void *second, void *third)
{
    ARG_UNUSED(first);
    ARG_UNUSED(second);
    ARG_UNUSED(third);
    uint32_t start = k_uptime_get_32();
    unsigned sequence = 0;
    for (;;) {
        k_msleep(5000);
        k_spinlock_key_t key = k_spin_lock(&guard);
        struct interval copy = interval;
        interval = (struct interval){0};
        k_spin_unlock(&guard, key);
        uint32_t end = k_uptime_get_32();
        printk("B117T,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
               sequence, end - start, copy.streams, copy.blocks, copy.longest_audio_gap_us,
               copy.frames, copy.changes, copy.bytes, copy.longest_draw_ms, copy.faults);
        printk("B117W,%u,%u,%u,%u,%u,%u,%u,%u\n", sequence, copy.audio_us, copy.audio_over,
               copy.updates, copy.worker_us, copy.worker_over, copy.latency_us, copy.latency_over);
        report_stack_space(sequence);
        ++sequence;
        start = end;
    }
}

K_THREAD_DEFINE(metrics_thread, 2304, report, NULL, NULL, NULL, 13, 0, 0);
