#include "pipeline.h"
#include <string.h>
int pipeline_state_init(Pipeline *s, const double *left, const double *right) {
    memset(s, 0, sizeof(*s));
    ladder_init(&s->ladder);
    mixer_init(&s->mixer, .5);
    if (fit_init(&s->fit, left, right))
        return -1;
    limiter_init(&s->limiter, es_gain(-6), ES_CUE_GAIN_DB, .1);
    return 0;
}
void pipeline_clear_history(Pipeline *s) {
    ladder_init(&s->ladder);
    s->previous_correction = 0;
    s->correction = NULL;
    s->monitor_unavailable = 0;
    s->fit.pos = 0;
    memset(s->fit.history, 0, sizeof(s->fit.history));
    memset(s->fit.low, 0, sizeof(s->fit.low));
    memset(s->fit.power, 0, sizeof(s->fit.power));
    memset(s->fit.ref_state, 0, sizeof(s->fit.ref_state));
    memset(s->fit.ref_db, 0, sizeof(s->fit.ref_db));
    for (int e = 0; e < 2; e++)
        for (int b = 0; b < 4; b++)
            s->fit.comp_gain[e][b] = 1;
    /* A mute applies from the first AI frame. Positive gains ramp up. */
    s->mixer.speech = fmin(1, s->mixer.target_speech);
    s->mixer.rest = fmin(1, s->mixer.target_rest);
    s->limiter.command_gain_db = s->limiter.gain_db = fmin(0, s->limiter.max_gain_db);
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
        pipeline_clear_history(s);
        limiter_process(&s->limiter, raw, out, 0);
        s->stats.faults++;
        s->stats.output_peak = 0;
        s->stats.gain_reduction_db = 120;
        s->stats.ladder_step = RAW;
        return;
    }
    /* Reject the entire candidate on an invalid auxiliary track. The output
     * owner must retain independent fallback even if a worker is corrupt. */
    if (s->correction) {
        for (int i = 0; i < ES_FRAMES; ++i)
            if (!isfinite(s->correction[i]) || fabsf(s->correction[i]) > 1e4f) {
                big = NULL;
                s->correction = NULL;
                break;
            }
    }
    ladder_process(&s->ladder, raw, big, small, seq, deadline, &b);
    s->stats.ladder_step = b.step;
    for (int i = 0; i < ES_FRAMES; i++)
        for (int e = 0; e < 2; e++)
            scaled_raw[2 * i + e] = b.raw[2 * i + e] * b.ai_weight[i];
    mixer_process(&s->mixer, scaled_raw, b.ai, ai_mix);
    /* Gain differences for the 19 non-speech stems share the same alignment
     * as speech. Fade them with BIG, ahead of the independent override. */
    for (int i = 0; i < ES_FRAMES; i++) {
        double phase = .5 * ES_PI * i / (ES_FRAMES - 1);
        float x = b.step == AI_BIG && s->correction ? s->correction[i] : 0;
        if (b.switched)
            x = (float)(x * sin(phase) + s->previous_correction * cos(phase));
        for (int ear = 0; ear < 2; ear++)
            ai_mix[2 * i + ear] += x;
        if (i == ES_FRAMES - 1)
            s->previous_correction = x;
    }
    s->correction = NULL;
    for (int i = 0; i < ES_SAMPLES; i++)
        normal[i] = ai_mix[i] + b.bypass[i];
    /* Run the prescription in the background. It can retain a long tail
     * from a previous AI estimate. An open override must not inherit that
     * tail, per-ear compression or a changed spatial image. */
    fit_process(&s->fit, s->stats.safety_active && s->ladder.danger ? b.raw : normal, fitted);
    ladder_danger(&s->ladder, s->stats.safety_active, &b, fitted, danger);
    /* Bring quiet cues forward gradually, starting at the opening crossfade.
     * No gain depends on an estimate of missing energy, a learned output or
     * the prior peak attenuation. A peak can always force a lower gain. */
    if (s->stats.safety_active)
        limiter_cue(&s->limiter, danger, out, s->monitor_unavailable ? 0 : ES_CUE_GAIN_DB);
    else
        limiter_process(&s->limiter, danger, out, 0);
    s->stats.effective_gain_db = s->limiter.gain_db;
    s->stats.output_peak = s->limiter.output_peak;
    s->stats.gain_reduction_db = s->limiter.reduction_db;
    s->stats.faults = s->limiter.faults + s->fit.faults;
}
