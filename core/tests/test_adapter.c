#include "adapter.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    pipeline_cfg cfg = {.speech_db = 0, .rest_db = 0, .ceiling_dbfs = -6, .fit_profile = "normal"};
    pipeline_stats st;
    safety_init();
    pipeline_init(&cfg);
    float raw[192], ai[96], out[192];
    for (int i = 0; i < 192; i++)
        raw[i] = .1f;
    for (int i = 0; i < 96; i++)
        ai[i] = .04f;
    for (int b = 0; b < 10; b++) {
        assert(safety_process(raw) == 0);
        pipeline_process(raw, NULL, 0, 0, out, &st);
    }
    assert(st.ladder_step == 0 && fabs(out[191] - .1) < 1e-6);
    cfg.speech_db = -INFINITY;
    cfg.rest_db = -INFINITY;
    pipeline_configure(&cfg);
    for (int b = 0; b < 300; b++)
        pipeline_process(raw, ai, 2, 0, out, &st);
    assert(st.output_rms == 0);
    pipeline_process(raw, ai, 2, 1, out, &st);
    pipeline_process(raw, ai, 2, 1, out, &st);
    assert(st.safety_class == 1 && st.peak > .09f);
    cfg.ceiling_dbfs = -30;
    memcpy(cfg.fit_profile, "moderate", 9);
    pipeline_configure(&cfg);
    pipeline_process(raw, ai, 1, 1, out, &st);
    assert(st.peak <= pow(10, -30.0 / 20));
    printf("adapter PASS exact_QNX_ABI config_mute_danger_fit_ceiling=pass\n");
    return 0;
}
