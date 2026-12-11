#include "mixer.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    Mixer s;
    mixer_init(&s, 1);
    float raw[192], ai[96], out[192];
    for (int i = 0; i < 96; i++) {
        ai[i] = .1f;
        raw[2 * i] = .3f;
        raw[2 * i + 1] = -.2f;
    }
    mixer_process(&s, raw, ai, out);
    for (int i = 0; i < 192; i++)
        assert(fabs(out[i] - raw[i]) < 1e-6);
    mixer_set(&s, 2, .1);
    double rise = 0;
    for (int n = 0; n < 200; n++) {
        double before = s.speech;
        mixer_process(&s, raw, ai, out);
        rise = fmax(rise, es_db(s.speech / before));
        assert(rise <= 1 + 1e-10);
    }
    assert(fabs(out[0] - .22) < 1e-6);
    assert(fabs(out[1] - .17) < 1e-6);
    mixer_set(&s, 0, 0);
    for (int n = 0; n < 150; n++)
        mixer_process(&s, raw, ai, out);
    assert(s.speech == 0 && s.rest == 0);
    printf("mixer PASS stereo_residual=preserved max_gain_rise_db=%.9f mute=exact\n", rise);
    return 0;
}
