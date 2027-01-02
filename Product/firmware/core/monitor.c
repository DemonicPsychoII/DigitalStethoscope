#include "monitor.h"

void pilot_notify_worker(struct pilot_monitor *monitor, uint32_t now, uint32_t cycle)
{
    if (!atomic_load(&monitor->waiting)) {
        monitor->first_cycle = cycle;
        /* Zero denotes no outstanding work. At wrap expire one millisecond conservatively. */
        atomic_store(&monitor->waiting, now ? now : UINT32_MAX);
    }
}

uint32_t pilot_claim_worker(struct pilot_monitor *monitor)
{
    atomic_store(&monitor->running, atomic_load(&monitor->waiting));
    atomic_store(&monitor->waiting, 0U);
    return monitor->first_cycle;
}

void pilot_complete_worker(struct pilot_monitor *monitor)
{
    atomic_store(&monitor->running, 0U);
}

static bool expired(unsigned stamp, uint32_t now)
{
    return stamp && now - stamp >= PILOT_WORKER_LIMIT_MS;
}

bool pilot_worker_stalled(const struct pilot_monitor *monitor, uint32_t now)
{
    return expired(atomic_load(&monitor->waiting), now) ||
           expired(atomic_load(&monitor->running), now);
}
