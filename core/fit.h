#ifndef EARSHOT_FIT_H
#define EARSHOT_FIT_H
#include "common.h"
#define FIT_TAPS 221
#define FIT_BANDS 6
typedef struct {
    double taps[2][FIT_TAPS], history[2][FIT_TAPS], gains_db[2][6];
    unsigned pos;
    double low[2][3], power[2][4], comp_gain[2][4], threshold_db[4], ratio[4];
    int bypass, compressor, reference;
    double ref_state[2][4][3][8], ref_db[2][4];
    uint64_t faults;
} Fit;
/* Audiograms sampled at 250,500,1000,2000,4000,6000 Hz; bounded [0,120] HL.
 * Reconfigure off the audio thread; FIR design uses libm but no OS/allocation. */
int fit_init(Fit *s, const double left[6], const double right[6]);
void fit_reference_design(const double *hl, double *taps);
void fit_nalr_gains(const double hl[6], double gain_db[6]);
double fit_response_db(const Fit *s, int ear, double hz);
void fit_process(Fit *s, const float in[ES_SAMPLES], float out[ES_SAMPLES]);
#endif
