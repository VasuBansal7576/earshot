#include "fit.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    double hl[6] = {30, 35, 30, 45, 50, 60}, want[6] = {0, 8.35, 15.8, 18.45, 19, 22.1},
           hz[6] = {250, 500, 1000, 2000, 4000, 6000};
    Fit s;
    assert(fit_init(&s, hl, hl) == 0);
    double max = 0;
    for (int k = 0; k < 6; k++) {
        assert(fabs(s.gains_db[0][k] - want[k]) < 1e-10);
        max = fmax(max, fabs(fit_response_db(&s, 0, hz[k]) - want[k]));
    }
    assert(max < .5);
    float in[192] = {0}, out[192];
    in[0] = .1f;
    in[1] = -.2f;
    fit_process(&s, in, out);
    for (int i = 0; i < 192; i++)
        assert(in[i] == out[i]);
    s.bypass = 0;
    s.compressor = 0;
    memset(s.history, 0, sizeof(s.history));
    s.pos = 0;
    fit_process(&s, in, out);
    for (int i = 0; i < 96; i++) {
        assert(fabs(out[2 * i] - .1 * s.taps[0][i]) < 1e-6);
        assert(fabs(out[2 * i + 1] + .2 * s.taps[1][i]) < 1e-6);
    }
    in[0] = INFINITY;
    fit_process(&s, in, out);
    for (int i = 0; i < 192; i++)
        assert(out[i] == 0);
    printf("fit PASS analytic_and_FIR_max_error_db=%.9f bypass=exact FIR_impulse=pass\n", max);
    return 0;
}
