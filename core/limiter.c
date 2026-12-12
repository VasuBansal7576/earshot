#include "limiter.h"
#include <string.h>
void limiter_init(Limiter *s, double ceiling, double cap, double rise) {
    memset(s, 0, sizeof(*s));
    s->ceiling = isfinite(ceiling) && ceiling > 0 ? fmin(ceiling, 1) : es_gain(-6);
    s->max_gain_db = isfinite(cap) ? es_clamp(cap, -120, 40) : 0;
    s->rise_db = isfinite(rise) ? es_clamp(rise, 0, 12) : .1;
    s->command_gain_db = s->gain_db = fmin(0, s->max_gain_db);
}
static void process(Limiter *s, const float *in, float *out, double requested, int cue) {
    double peak = 0;
    int bad = !isfinite(requested);
    for (int i = 0; i < ES_SAMPLES; i++) {
        bad |= !isfinite(in[i]);
        if (isfinite(in[i]))
            peak = fmax(peak, fabs((double)in[i]));
    }
    s->input_peak = peak;
    s->output_peak = 0;
    if (bad) {
        memset(out, 0, ES_SAMPLES * sizeof(float));
        s->faults++;
        s->reduction_db = 120;
        return;
    }
    double want = fmin(es_clamp(requested, -2000, 40), s->max_gain_db);
    /* Commanded amplification is slew limited independently of the current
     * block's peak attenuation. Feeding transient attenuation into command
     * state would retain a false gain reduction on the next quiet block. */
    s->command_gain_db = fmin(want, s->command_gain_db + s->rise_db);
    double limit = peak > 0 ? es_db(s->ceiling / peak) : s->command_gain_db;
    s->gain_db = fmin(s->command_gain_db, limit);
    s->reduction_db = fmax(0, s->command_gain_db - s->gain_db);
    double gain = es_gain(s->gain_db);
    /* Round ceiling toward zero so conversion to float cannot exceed it. */
    float ceiling = (float)s->ceiling;
    if ((double)ceiling > s->ceiling)
        ceiling = nextafterf(ceiling, 0);
    if (cue && peak * es_gain(s->command_gain_db) > .85 * ceiling) {
        /* A single sharp transient should not duck an entire short beep.
         * Apply the same monotone soft knee to BOTH channels of each pair.
         * The knee starts at 85% and approaches the ceiling from below.
         * This trades distortion at high drive for preserving quiet samples.
         * Report the maximum attenuation, never just the last sample. */
        double drive = es_gain(s->command_gain_db);
        double knee = .85 * ceiling, width = ceiling - knee, minimum = drive;
        for (int i = 0; i < ES_SAMPLES; i += 2) {
            double magnitude = fmax(fabs(in[i]), fabs(in[i + 1])) * drive;
            double g = drive;
            if (magnitude > knee) {
                double x = magnitude - knee;
                g *= (knee + width * x / (width + x)) / magnitude;
            }
            minimum = fmin(g, minimum);
            for (int j = i; j < i + 2; j++) {
                out[j] = (float)es_clamp(in[j] * g, -ceiling, ceiling);
                s->output_peak = fmax(s->output_peak, fabs(out[j]));
            }
        }
        s->gain_db = es_db(minimum);
        s->reduction_db = fmax(0, s->command_gain_db - s->gain_db);
        return;
    }
    for (int i = 0; i < ES_SAMPLES; i++) {
        double x = (double)in[i] * gain;
        out[i] = (float)es_clamp(x, -ceiling, ceiling);
        s->output_peak = fmax(s->output_peak, fabs(out[i]));
    }
}

void limiter_process(Limiter *s, const float *in, float *out, double requested) {
    process(s, in, out, requested, 0);
}
void limiter_cue(Limiter *s, const float *in, float *out, double requested) {
    process(s, in, out, requested, 1);
}
