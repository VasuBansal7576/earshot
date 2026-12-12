#include "ai_engine.h"
#include "safety_engine.h"
#include "pipeline.h"
#include <string.h>
#include <math.h>
#ifdef STUB_AI
static float history[64];
int ai_init(const char *dir) {
    (void)dir;
    ai_reset();
    return 0;
}
void ai_reset(void) {
    memset(history, 0, sizeof(history));
}
int ai_step(const float in[192], float out[96]) {
    float mono[96];
    for (int i = 0; i < 96; i++)
        mono[i] = (in[i * 2] + in[i * 2 + 1]) * .5f;
    memcpy(out, history, sizeof(history));
    memcpy(out + 64, mono, 32 * sizeof(float));
    memcpy(history, mono + 32, sizeof(history));
    return 0;
}
#endif
#ifdef STUB_SAFETY
void safety_init(void) {}
int safety_process(const float in[192]) {
    (void)in;
    return 0;
}
#endif
#ifdef STUB_PIPELINE
void pipeline_new_stream(void) {}
void pipeline_init(const pipeline_cfg *c) {
    (void)c;
}
void pipeline_configure(const pipeline_cfg *c) {
    (void)c;
}
void pipeline_process(const float raw[192], const float *ai, int src, int safety, float out[192],
                      pipeline_stats *s) {
    (void)ai;
    (void)src;
    memset(s, 0, sizeof(*s));
    s->safety_class = safety;
    memcpy(out, raw, 192 * sizeof(float));
    double en = 0;
    for (int i = 0; i < 192; i++) {
        en += raw[i] * raw[i];
        s->peak = fmaxf(s->peak, fabsf(out[i]));
    }
    s->input_rms = s->output_rms = sqrt(en / 192);
}

#endif
