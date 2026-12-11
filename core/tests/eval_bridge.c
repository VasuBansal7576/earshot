/* Host evaluation adapter only. No application should link this singleton API. */
#include "pipeline.h"
#include <string.h>
static Safety detector;
void eval_reset(void) {
    safety_state_init(&detector, 0);
}
void eval_safety(const float *input, int blocks, int *classes, int *active) {
    for (int b = 0; b < blocks; b++) {
        SafetyResult r = safety_state_process(&detector, input + b * ES_SAMPLES);
        classes[b] = r.class_id;
        active[b] = r.active;
    }
}
void eval_safety_modes(const float *input, int blocks, int *classes, int *active, int *provisional,
                       int *confirmed) {
    for (int b = 0; b < blocks; b++) {
        SafetyResult r = safety_state_process(&detector, input + b * ES_SAMPLES);
        classes[b] = r.class_id;
        active[b] = r.active;
        provisional[b] = detector.provisional;
        confirmed[b] = detector.confirmed_class;
    }
}
void eval_fit_gains(const double *hl, double *analytic, double *response, double *taps) {
    Fit s;
    fit_init(&s, hl, hl);
    memcpy(analytic, s.gains_db[0], 6 * sizeof(double));
    double hz[6] = {250, 500, 1000, 2000, 4000, 6000};
    for (int k = 0; k < 6; k++)
        response[k] = fit_response_db(&s, 0, hz[k]);
    memcpy(taps, s.taps[0], FIT_TAPS * sizeof(double));
}
void eval_fir_fixture(const double *taps, const float *input, int blocks, float *output) {
    Fit s;
    memset(&s, 0, sizeof(s));
    for (int e = 0; e < 2; e++) {
        memcpy(s.taps[e], taps, FIT_TAPS * sizeof(double));
        for (int k = 0; k < 4; k++)
            s.comp_gain[e][k] = 1;
    }
    for (int n = 0; n < blocks; n++)
        fit_process(&s, input + n * ES_SAMPLES, output + n * ES_SAMPLES);
}
void eval_fit_audio(const double *left, const double *right, const float *input, int blocks,
                    int compression, float *output) {
    Fit s;
    fit_init(&s, left, right);
    s.bypass = 0;
    s.compressor = compression;
    for (int n = 0; n < blocks; n++)
        fit_process(&s, input + n * ES_SAMPLES, output + n * ES_SAMPLES);
}
void eval_pipeline_raw(const float *input, int blocks, float *output, double *stats) {
    Pipeline s;
    double hl[6] = {0};
    pipeline_state_init(&s, hl, hl);
    s.fit.bypass = 1;
    double peak = 0;
    for (int n = 0; n < blocks; n++) {
        pipeline_state_process(&s, input + n * ES_SAMPLES, NULL, NULL, (uint64_t)n, 0, NULL,
                               output + n * ES_SAMPLES);
        peak = fmax(peak, s.stats.output_peak);
    }
    stats[0] = peak;
    stats[1] = (double)s.stats.faults;
    stats[2] = (double)s.stats.blocks;
}
