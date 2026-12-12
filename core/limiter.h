#ifndef EARSHOT_LIMITER_H
#define EARSHOT_LIMITER_H
#include "common.h"
typedef struct {
    double ceiling, max_gain_db, rise_db, command_gain_db, gain_db, reduction_db, input_peak,
        output_peak;
    uint64_t faults;
} Limiter;
/* Ceiling is linear (0,1]; gain cap and allowed rise are dB/block.
 * requested_db is gain of THIS final stage. Only current signal peaks
 * affect its attenuation. Requested gain has its own
 * rise slew; peak attenuation releases as soon as the current peak permits. */
void limiter_init(Limiter *s, double ceiling, double max_gain_db, double rise_db);
void limiter_process(Limiter *s, const float in[ES_SAMPLES], float out[ES_SAMPLES],
                     double requested_db);
/* Same limits, pair-linked soft knee for a short raw warning. */
void limiter_cue(Limiter *s, const float in[ES_SAMPLES], float out[ES_SAMPLES],
                 double requested_db);
#endif
