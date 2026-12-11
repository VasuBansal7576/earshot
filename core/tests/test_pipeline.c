#include "pipeline.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    Pipeline s;
    double hl[6] = {0};
    assert(pipeline_state_init(&s, hl, hl) == 0);
    float in[192], out[192], ai[96];
    SafetyResult safety = {1, SAFETY_SIREN, 334};
    mixer_set(&s.mixer, 0, 0);
    double max = 0;
    for (uint64_t n = 0; n < 1000; n++) {
        for (int i = 0; i < 192; i++)
            in[i] = .05f;
        for (int i = 0; i < 96; i++)
            ai[i] = n % 2 ? 100 : .02f;
        AIResult a = {ai, n, 100, 1};
        double prev = s.last_total_db;
        pipeline_state_process(&s, in, &a, NULL, n, 101, &safety, out);
        assert(s.last_total_db <= prev + s.total_gain_rise_db + 1e-8);
        assert(s.last_total_db <= s.total_gain_cap_db + 1e-8);
        for (int i = 0; i < 192; i++) {
            assert(isfinite(out[i]));
            assert(fabs(out[i]) <= s.limiter.ceiling);
            max = fmax(max, fabs(out[i]));
        }
    }
    in[100] = NAN;
    pipeline_state_process(&s, in, NULL, NULL, 1001, 101, &safety, out);
    for (int i = 0; i < 192; i++)
        assert(out[i] == 0);
    /* A fluctuating raw-only stream below ceiling must stay transparent;
     * a recent-window peak reference must never ratchet gain toward silence. */
    assert(pipeline_state_init(&s, hl, hl) == 0);
    double largest_error = 0;
    float delay[128] = {0};
    unsigned pos = 0;
    uint32_t random = 81;
    for (uint64_t n = 0; n < 1000; n++) {
        for (int i = 0; i < 192; i++) {
            random = 1664525 * random + 1013904223;
            in[i] = (float)((random / 4294967296.0 - .5) * .2);
        }
        pipeline_state_process(&s, in, NULL, NULL, n, 0, NULL, out);
        for (int i = 0; i < 96; i++) {
            for (int e = 0; e < 2; e++) {
                largest_error = fmax(largest_error, fabs(out[2 * i + e] - delay[2 * pos + e]));
                delay[2 * pos + e] = in[2 * i + e];
            }
            pos = (pos + 1) % 64;
        }
    }
    assert(largest_error < 1e-6);
    assert(pipeline_state_init(&s, hl, hl) == 0);
    for (int i = 0; i < 192; i++)
        in[i] = 0;
    for (int i = 0; i < 96; i++)
        ai[i] = 100;
    for (uint64_t n = 0; n < 10; n++) {
        AIResult a = {ai, n, 0, 1};
        pipeline_state_process(&s, in, &a, NULL, n, 0, NULL, out);
        for (int i = 0; i < 192; i++)
            assert(out[i] == 0);
        assert(s.last_total_db <= s.total_gain_cap_db);
    }
    printf("pipeline raw-only transparency PASS blocks=1000 max_error=%.9f\n", largest_error);
    printf("pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=%.9f "
           "total_gain_cap_and_slew=pass fault_silence=pass\n",
           max);
    return 0;
}
