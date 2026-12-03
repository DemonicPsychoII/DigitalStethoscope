/* Including the units permits erasure inspection without exposing firmware internals. */
#define main simulation_main
#include "simulation.c"
#undef main
static int64_t timepoint_preemption_milliseconds;
static int64_t semaphore_preemption_milliseconds;

static k_timepoint_t calculate_timepoint_after_preemption(k_timeout_t timeout)
{
    time_milliseconds += timepoint_preemption_milliseconds;
    timepoint_preemption_milliseconds = 0;
    return sys_timepoint_calc(timeout);
}

static int take_semaphore_after_preemption(struct k_sem *semaphore, k_timeout_t timeout)
{
    if(!K_TIMEOUT_EQ(timeout, K_NO_WAIT))
    {
        time_milliseconds += semaphore_preemption_milliseconds;
        semaphore_preemption_milliseconds = 0;
    }
    return k_sem_take(semaphore, timeout);
}

#define sys_timepoint_calc calculate_timepoint_after_preemption
#define k_sem_take         take_semaphore_after_preemption
#include "../../L2_application/L2_COMMUNICATION/communication.c"
#undef k_sem_take
#undef sys_timepoint_calc

static bool memory_is_clear(const void *data, size_t size)
{
    const unsigned char *bytes = data;
    bool is_clear = true;
    for(size_t index = 0; index < size; index++)
    {
        is_clear = is_clear && bytes[index] == 0;
    }
    return is_clear;
}

enum
{
    WHITE_BOX_REGISTRATION_CHANGE = 1, /* A later registration publishes another server Device id. */
    WHITE_BOX_CLOCK_STEP = 2,          /* The thread applies an anchor that steps UTC forward by one hour. */
};

static void change_worker_state(int value)
{
    if(value == WHITE_BOX_REGISTRATION_CHANGE)
    {
        snprintf(communication_ServerDeviceId, sizeof(communication_ServerDeviceId), "%s", "7999");
        communication_publishDeliveryPrerequisites();
    }
    else if(value == WHITE_BOX_CLOCK_STEP)
    {
        k_spinlock_key_t key = k_spin_lock(&communication_ControlLock);
        communication_AppliedTimeAnchor.utc_seconds += 3600U;
        k_spin_unlock(&communication_ControlLock, key);
    }
    else
    {
        abort();
    }
}

static void probe_retry_gap(const char *scenario)
{
    horizon_milliseconds = 1000;
    const k_timepoint_t delivery_deadline = sys_timepoint_calc(K_MSEC(100));

    if(strcmp(scenario, "retry-gap-preempt-cap") == 0)
    {
        time_milliseconds = 70;
        timepoint_preemption_milliseconds = 20;
    }
    else
    {
        semaphore_preemption_milliseconds = 80;
        if(strcmp(scenario, "retry-gap-preempt-start") == 0)
        {
            events[0] = (struct event){.time_milliseconds = 90, .kind = "start"};
            event_count = 1;
        }
    }

    const k_timepoint_t wait_deadline = communication_limitDeadline(delivery_deadline, K_MSEC(200));
    const int result = communication_waitUntil(COMMUNICATION_WAIT_DELAY, wait_deadline);

    trace("retry_gap_result", result);
}

int main(int argument_count, char **arguments)
{
    if(argument_count == 2 && strncmp(arguments[1], "retry-gap-preempt-", sizeof("retry-gap-preempt-") - 1U) == 0)
    {
        probe_retry_gap(arguments[1]);
        return 0;
    }
    white_box_handler = change_worker_state;
    if(argument_count == 2 && strcmp(arguments[1], "coalesced-boot-resume") == 0)
    {
        horizon_milliseconds = 6000;
        communication_StoredNetwork = record;
        communication_StoredNetworkIsValid = true;
        communication_BootJoinIsPending = true;
        (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STARTED);
        (void)communication_postEvent(COMMUNICATION_EVENT_LISTENING_STOPPED);
        communication_runIdleCycle();
        snapshot();
        return 0;
    }
    int result = simulation_main();
    trace("stored_buffer_cleared", memory_is_clear(&communication_StoredNetwork, sizeof(communication_StoredNetwork)));
    trace("request_password_cleared", memory_is_clear(communication_PageRequest.network.password, sizeof(communication_PageRequest.network.password)));
    return result;
}
