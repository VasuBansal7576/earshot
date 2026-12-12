#ifndef EARSHOT_PIPELINE_H
#define EARSHOT_PIPELINE_H
#include "fit.h"
#include "ladder.h"
#include "limiter.h"
#include "mixer.h"
#include "safety.h"
/* Reserve one additional 3 dB of digital gain for an open warning lane.
 * This is a maximum, never a target SPL. 0 dB is a useful control. */
#ifndef ES_CUE_GAIN_DB
#define ES_CUE_GAIN_DB 3.0
#endif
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
    const float *correction;
    float previous_correction;
    int monitor_unavailable;
} Pipeline;
int pipeline_state_init(Pipeline *s, const double left[6], const double right[6]);
/* Start a distinct recording without redesigning the profile or
 * reusing audio, delay lines, gain history or limiter state. */
void pipeline_clear_history(Pipeline *s);
/* Safety runs in its own higher-priority process; pass its current authoritative
 * result. NULL means inactive (caller must handle safety-process health).
 * Raw/result buffers cannot alias out. No waits, clocks, OS calls or heap. */
void pipeline_state_process(Pipeline *s, const float raw[ES_SAMPLES], const AIResult *big,
                            const AIResult *small, uint64_t seq, uint64_t deadline_ns,
                            const SafetyResult *safety, float out[ES_SAMPLES]);
#endif
