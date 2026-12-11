#include "mixer.h"
void mixer_init(Mixer *s, double slew) {
    s->speech = s->rest = s->target_speech = s->target_rest = 1;
    s->slew_db = isfinite(slew) ? es_clamp(slew, 0, 12) : .5;
}
void mixer_set(Mixer *s, double speech, double rest) {
    s->target_speech = es_clamp(es_finite(speech), 0, es_gain(12));
    s->target_rest = es_clamp(es_finite(rest), 0, es_gain(12));
}
static double advance(double old, double target, double db) {
    /* dB floor makes exact mute reachable without a log(0). */
    double a = es_db(fmax(old, 1e-6)), b = es_db(fmax(target, 1e-6));
    double x = es_gain(a + es_clamp(b - a, -db, db));
    return target == 0 && x <= 1.000001e-6 ? 0 : x;
}
void mixer_process(Mixer *s, const float *raw, const float *ai, float *out) {
    double speech = advance(s->speech, s->target_speech, s->slew_db),
           rest = advance(s->rest, s->target_rest, s->slew_db);
    for (int i = 0; i < ES_FRAMES; i++) {
        double t = (i + 1.0) / ES_FRAMES, a = s->speech + t * (speech - s->speech),
               b = s->rest + t * (rest - s->rest);
        for (int e = 0; e < 2; e++)
            out[2 * i + e] = (float)(a * ai[i] + b * ((double)raw[2 * i + e] - ai[i]));
    }
    s->speech = speech;
    s->rest = rest;
}
