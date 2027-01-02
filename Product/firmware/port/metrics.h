#ifndef PILOT_METRICS_H
#define PILOT_METRICS_H
#include <stdbool.h>
#include <stdint.h>

#ifdef B117_TIMING
uint32_t timing_cycle(void);
uint64_t timing_processor(void);
void timing_audio_start(void);
void timing_audio_block(uint64_t start);
void timing_worker_update(uint64_t start, uint32_t signal);
void timing_display_frame(uint32_t duration_ms, unsigned bytes);
void timing_failed(void);
#else
static inline uint32_t timing_cycle(void) { return 0; }
static inline uint64_t timing_processor(void) { return 0; }
static inline void timing_audio_start(void) {}
static inline void timing_audio_block(uint64_t start) { (void)start; }
static inline void timing_worker_update(uint64_t start, uint32_t signal)
{
    (void)start;
    (void)signal;
}
static inline void timing_display_frame(uint32_t duration_ms, unsigned bytes)
{
    (void)duration_ms;
    (void)bytes;
}
static inline void timing_failed(void) {}
#endif
#endif
