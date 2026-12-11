#ifndef EARSHOT_PIPELINE_H
#define EARSHOT_PIPELINE_H
#include "fit.h"
#include "ladder.h"
#include "limiter.h"
#include "mixer.h"
#include "safety.h"
typedef struct {
    double input_peak, output_peak, gain_reduction_db, effective_gain_db;
    LadderStep ladder_step;
    int safety_active;
    SafetyClass safety_class;
    uint64_t blocks, faults;
} PipelineStats;
typedef struct {
    Ladder ladder;
    Mixer mixer;
    Fit fit;
    Limiter limiter;
    PipelineStats stats;
    double total_gain_cap_db, total_gain_rise_db, last_total_db, reference_peaks[4];
    unsigned ref_pos;
} Pipeline;
int pipeline_state_init(Pipeline *s, const double left[6], const double right[6]);
/* Safety runs in its own higher-priority process; pass its current authoritative
 * result. NULL means inactive (caller must handle safety-process health).
 * Raw/result buffers cannot alias out. No waits, clocks, OS calls or heap. */
void pipeline_state_process(Pipeline *s, const float raw[ES_SAMPLES], const AIResult *big,
                            const AIResult *small, uint64_t seq, uint64_t deadline_ns,
                            const SafetyResult *safety, float out[ES_SAMPLES]);
#endif
