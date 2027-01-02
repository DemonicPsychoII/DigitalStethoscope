#ifndef PILOT_TEST_KERNEL_H
#define PILOT_TEST_KERNEL_H
#include <stdlib.h>
#include <stdint.h>
struct k_spinlock { int held; };
typedef int k_spinlock_key_t;
static inline int k_spin_lock(struct k_spinlock *lock)
{
    if (lock->held) { abort(); }
    lock->held = 1;
    return 17;
}
static inline void k_spin_unlock(struct k_spinlock *lock, int key)
{
    if (lock->held != 1 || key != 17) { abort(); }
    lock->held = 0;
}
#endif
