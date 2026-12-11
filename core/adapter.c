#include "adapter.h"
#include "pipeline.h"
#include <string.h>
static Safety safety_engine;
static Pipeline output_engine;
static Fit profiles[4];
static int initialized;
/* Six-band audiograms copied from hearing/profiles.json, skipping 3 and 8 kHz.
 * Values are sampled at 250,500,1000,2000,4000,6000 Hz. */
static const double audiograms[4][2][6] = {{{0, 0, 0, 0, 0, 0}, {0, 0, 0, 0, 0, 0}},
                                           {{25, 35, 25, 25, 40, 35}, {20, 20, 20, 15, 35, 35}},
                                           {{30, 35, 30, 45, 50, 60}, {25, 35, 35, 40, 55, 55}},
                                           {{15, 15, 25, 35, 55, 65}, {20, 20, 30, 45, 60, 60}}};
void safety_init(void) {
    safety_state_init(&safety_engine, 0);
}
int safety_process(const float in[192]) {
    return (int)safety_state_process(&safety_engine, in).class_id;
}
static double db_gain(float db) {
    if (isnan(db))
        return 0;
    if (isinf(db))
        return db > 0 ? es_gain(12) : 0;
    return db <= -120 ? 0 : es_gain(es_clamp(db, -120, 12));
}
void pipeline_configure(const pipeline_cfg *cfg) {
    if (!cfg || !initialized)
        return;
    mixer_set(&output_engine.mixer, db_gain(cfg->speech_db), db_gain(cfg->rest_db));
    double ceiling = isfinite(cfg->ceiling_dbfs) ? es_clamp(cfg->ceiling_dbfs, -120, 0) : -6;
    output_engine.limiter.ceiling = es_gain(ceiling);
    char name[17];
    memcpy(name, cfg->fit_profile, 16);
    name[16] = '\0';
    int p = 0;
    if (!strcmp(name, "mild"))
        p = 1;
    else if (!strcmp(name, "moderate"))
        p = 2;
    else if (!strcmp(name, "sloping_hf") || !strcmp(name, "sloping"))
        p = 3;
    /* Preserve running convolution/envelope state across changes. */
    memcpy(output_engine.fit.taps, profiles[p].taps, sizeof(output_engine.fit.taps));
    memcpy(output_engine.fit.gains_db, profiles[p].gains_db, sizeof(output_engine.fit.gains_db));
    output_engine.fit.bypass = p == 0;
}
void pipeline_init(const pipeline_cfg *cfg) {
    initialized = 0;
    pipeline_state_init(&output_engine, audiograms[0][0], audiograms[0][1]);
    for (int p = 0; p < 4; p++)
        fit_init(&profiles[p], audiograms[p][0], audiograms[p][1]);
    initialized = 1;
    pipeline_configure(cfg);
}
void pipeline_process(const float raw[192], const float *ai, int source, int safety_class,
                      float out[192], pipeline_stats *st) {
    if (!initialized) {
        memset(out, 0, ES_SAMPLES * sizeof(float));
        if (st) {
            memset(st, 0, sizeof(*st));
            st->clamped = 1;
        }
        return;
    }
    uint64_t seq = output_engine.stats.blocks;
    uint64_t previous_faults = output_engine.stats.faults;
    AIResult result = {ai, seq, 0, ai != NULL};
    SafetyResult safety = {safety_class >= 1 && safety_class <= 4,
                           (SafetyClass)(safety_class >= 1 && safety_class <= 4 ? safety_class : 0),
                           0};
    pipeline_state_process(&output_engine, raw, source == 2 ? &result : NULL,
                           source == 1 ? &result : NULL, seq, 0, &safety, out);
    if (st) {
        double input_energy = 0, output_energy = 0;
        for (int i = 0; i < ES_SAMPLES; i++) {
            double x = es_finite(raw[i]);
            input_energy += x * x;
            output_energy += (double)out[i] * out[i];
        }
        st->input_rms = (float)sqrt(input_energy / ES_SAMPLES);
        st->output_rms = (float)sqrt(output_energy / ES_SAMPLES);
        st->peak = (float)output_engine.stats.output_peak;
        st->gain_reduction_db = (float)output_engine.stats.gain_reduction_db;
        st->ladder_step = output_engine.stats.ladder_step;
        st->safety_class = output_engine.stats.safety_class;
        st->clamped = output_engine.stats.gain_reduction_db > 1e-6 ||
                      output_engine.stats.faults > previous_faults;
    }
}
