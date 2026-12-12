/* Keep a surviving speech model current when a few input pulses were skipped.
 * No model state leaves the worker. On failure the caller must cold reset. */
#ifndef EARSHOT_GAP_FILL_H
#define EARSHOT_GAP_FILL_H
#include "runtime.h"
#include "agc.h"
#include "ai_engine.h"

enum { GAP_SKIP_LIMIT = 4, GAP_STEP_LIMIT = 6 };
#define GAP_BUDGET_NS 15000000ULL
#define GAP_STALE_NS 48000000ULL

static int fill_gap(const audio_ring *input, const shared_ctl *ctl,
                    uint64_t last, uint64_t previous, unsigned session,
                    audio_block *current, EarshotAGC *level, double gains[64], unsigned *steps) {
    const uint64_t start = es_now();
    *steps = 0;
    if (!session || current->session != session || current->id <= last ||
        current->id - last < 2 || current->id - last > GAP_SKIP_LIMIT + 1 ||
        current->seq <= previous || current->seq - previous != current->id - last)
        return 0;
    double gain = 0;
    for (unsigned n = 1; n <= GAP_STEP_LIMIT + 1; ++n) {
        uint64_t id = last + n;
        uint64_t head = atomic_load_explicit(&input->head, memory_order_acquire);
        audio_block packet;
        uint64_t now = es_now();
        if (id <= last || previous + n <= previous || head < current->id || id > head ||
            head - id >= ES_RING || now - start > GAP_BUDGET_NS || atomic_load(&ctl->multitrack) ||
            !es_get(input, id, &packet) || packet.id != id || packet.seq != previous + n ||
            packet.session != session || now - packet.arrival_ns > GAP_STALE_NS)
            return 0;
        if (id == head) {
            for (int i = 0; i < 64; ++i) gains[i] = gain;
            *current = packet;
            return 1;
        }
        if (n > GAP_STEP_LIMIT) return 0;
        float scaled[192], discard[96];
        gain = earshot_agc_process(level, packet.audio, scaled);
        if (ai_step(scaled, discard)) return 0;
        ++*steps;
    }
    return 0;
}
#endif
