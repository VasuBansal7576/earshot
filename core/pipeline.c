#include "pipeline.h"
#include <string.h>
int pipeline_state_init(Pipeline *s, const double *left, const double *right) {
    memset(s, 0, sizeof(*s));
    ladder_init(&s->ladder);
    mixer_init(&s->mixer, .5);
    if (fit_init(&s->fit, left, right))
        return -1;
    limiter_init(&s->limiter, es_gain(-6), 0, .1);
    s->total_gain_cap_db = 12;
    s->total_gain_rise_db = .1;
    return 0;
}
void pipeline_state_process(Pipeline *s, const float *raw, const AIResult *big,
                            const AIResult *small, uint64_t seq, uint64_t deadline,
                            const SafetyResult *safety, float *out) {
    LadderBlock b;
    float scaled_raw[ES_SAMPLES], ai_mix[ES_SAMPLES], normal[ES_SAMPLES], danger[ES_SAMPLES],
        fitted[ES_SAMPLES];
    int bad = 0;
    double peak = 0;
    for (int i = 0; i < ES_SAMPLES; i++) {
        bad |= !isfinite(raw[i]);
        if (isfinite(raw[i]))
            peak = fmax(peak, fabs(raw[i]));
    }
    s->stats.blocks++;
    s->stats.input_peak = peak;
    s->stats.safety_active = safety && safety->active;
    s->stats.safety_class = s->stats.safety_active ? safety->class_id : SAFETY_NONE;
    if (bad) {
        /* Clear contaminated state and force limiter's documented block fault path. */
        ladder_init(&s->ladder);
        memset(s->fit.history, 0, sizeof(s->fit.history));
        memset(s->fit.low, 0, sizeof(s->fit.low));
        limiter_process(&s->limiter, raw, out, 0);
        s->stats.faults++;
        s->stats.output_peak = 0;
        s->stats.gain_reduction_db = 120;
        s->stats.ladder_step = RAW;
        return;
    }
    ladder_process(&s->ladder, raw, big, small, seq, deadline, &b);
    s->stats.ladder_step = b.step;
    for (int i = 0; i < ES_FRAMES; i++)
        for (int e = 0; e < 2; e++)
            scaled_raw[2 * i + e] = b.raw[2 * i + e] * b.ai_weight[i];
    mixer_process(&s->mixer, scaled_raw, b.ai, ai_mix);
    for (int i = 0; i < ES_SAMPLES; i++)
        normal[i] = ai_mix[i] + b.bypass[i];
    ladder_danger(&s->ladder, s->stats.safety_active, &b, ai_mix, normal, danger);
    fit_process(&s->fit, danger, fitted);
    double raw_peak = 0, fit_peak = 0;
    for (int i = 0; i < ES_SAMPLES; i++) {
        raw_peak = fmax(raw_peak, fabs(b.raw[i]));
        fit_peak = fmax(fit_peak, fabs(fitted[i]));
    }
    s->reference_peaks[s->ref_pos] = raw_peak;
    s->ref_pos = (s->ref_pos + 1) % 4;
    double reference = 0;
    for (int i = 0; i < 4; i++)
        reference = fmax(reference, s->reference_peaks[i]);
    /* With no source energy anywhere in the FIR support, finite AI-only
     * energy has no permitted aggregate gain. Suppress it without pushing the
     * limiter into an arbitrarily long recovery from a log(0) reference. */
    if (reference == 0) {
        int finite = 1;
        for (int i = 0; i < ES_SAMPLES; i++)
            finite &= isfinite(fitted[i]);
        if (finite) {
            memset(fitted, 0, sizeof(fitted));
            fit_peak = 0;
        }
    }
    /* Treat intrinsic attenuation as unity for the gain envelope. Counting it
     * as negative gain would repeatedly ratchet ordinary raw audio downward. */
    double ratio = fit_peak > 0 ? fmax(0, es_db(fit_peak / fmax(reference, 1e-30))) : 0;
    double cap = es_clamp(es_finite(s->total_gain_cap_db), -120, 40),
           rise = es_clamp(es_finite(s->total_gain_rise_db), 0, 12);
    double allowed = fmin(cap, s->last_total_db + rise), request = fmin(0, allowed - ratio);
    limiter_process(&s->limiter, fitted, out, request);
    s->last_total_db = fit_peak > 0 ? ratio + s->limiter.gain_db : fmin(s->last_total_db, 0);
    s->stats.effective_gain_db = s->last_total_db;
    s->stats.output_peak = s->limiter.output_peak;
    s->stats.gain_reduction_db = fmax(0, -s->limiter.gain_db);
    s->stats.faults = s->limiter.faults + s->fit.faults;
}
