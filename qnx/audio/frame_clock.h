#ifndef EARSHOT_AUDIO_FRAME_CLOCK_H
#define EARSHOT_AUDIO_FRAME_CLOCK_H
#include <stdint.h>

/* Timestamps refer to completed capture periods. Keep the original clock
 * when the VM wakes up late. Never compress more than 1/4 of one 6 ms
 * computation slot, even if several DMA periods arrived at once. */
static inline uint64_t release_at(uint64_t epoch, unsigned count, uint64_t published) {
    const uint64_t period = 6000000;
    uint64_t target = epoch + count * period;
    uint64_t earliest = published + period * 3 / 4;
    return target > earliest ? target : earliest;
}
#endif
