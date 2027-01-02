#ifndef PILOT_MONITOR_H
#define PILOT_MONITOR_H

#include <stdbool.h>
#include <stdint.h>
#include <stdatomic.h>

#define PILOT_WORKER_LIMIT_MS 2000U

struct pilot_monitor {
    atomic_uint waiting;
    atomic_uint running;
    uint32_t first_cycle;
};

/** The producer and consumer serialize notification and claim under the audio state lock. */
void pilot_notify_worker(struct pilot_monitor *monitor, uint32_t now, uint32_t cycle);
uint32_t pilot_claim_worker(struct pilot_monitor *monitor);
void pilot_complete_worker(struct pilot_monitor *monitor);
bool pilot_worker_stalled(const struct pilot_monitor *monitor, uint32_t now);

#endif
