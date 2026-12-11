#include "limiter.h"
#include <assert.h>
#include <float.h>
#include <stdio.h>
static uint32_t rng = 43;
static double random01(void) {
    rng = 1664525 * rng + 1013904223;
    return rng / 4294967296.0;
}
int main(void) {
    Limiter s;
    limiter_init(&s, es_gain(-6), 12, .1);
    float in[192], out[192];
    double max = 0, maxrise = 0;
    uint64_t total_faults = 0;
    for (int n = 0; n < 10000; n++) {
        limiter_init(&s, es_gain(-6), 12, .1);
        s.command_gain_db = s.gain_db = -30 + random01() * 30;
        for (int i = 0; i < 192; i++)
            in[i] = (float)((random01() * 2 - 1) * (n % 3 == 0 ? 100 : 1));
        if (n % 11 == 0)
            in[n % 192] = NAN;
        if (n % 17 == 0)
            in[n % 192] = INFINITY;
        double previous = s.command_gain_db;
        uint64_t faults = s.faults;
        limiter_process(&s, in, out, 12);
        total_faults += s.faults - faults;
        maxrise = fmax(maxrise, s.command_gain_db - previous);
        assert(s.command_gain_db <= previous + s.rise_db + 1e-10);
        assert(s.gain_db <= s.max_gain_db);
        for (int i = 0; i < 192; i++) {
            assert(isfinite(out[i]));
            assert(fabs(out[i]) <= s.ceiling);
            if (s.faults > faults)
                assert(out[i] == 0);
            max = fmax(max, fabs(out[i]));
        }
    }
    /* In-place fault detection must not erase evidence before scanning all input. */
    limiter_init(&s, es_gain(-6), 12, .1);
    in[0] = FLT_MAX;
    limiter_process(&s, in, out, 12);
    assert(s.output_peak <= s.ceiling);
    in[191] = NAN;
    limiter_process(&s, in, in, 0);
    for (int i = 0; i < 192; i++)
        assert(in[i] == 0);
    /* Real overload release is bounded and completes; silence restores unity
     * without an audible gain jump, and the next speech block is transparent. */
    Limiter release;
    limiter_init(&release, es_gain(-6), 0, .1);
    for (int i = 0; i < 192; i++)
        in[i] = 100;
    limiter_process(&release, in, out, 0);
    assert(release.reduction_db > 40);
    for (int n = 0; n < 500; n++) {
        for (int i = 0; i < 192; i++)
            in[i] = .05f;
        double previous = release.command_gain_db;
        limiter_process(&release, in, out, 0);
        assert(release.command_gain_db >= previous &&
               release.command_gain_db <= previous + .1 + 1e-10);
        assert(release.reduction_db == 0 && out[0] == in[0]);
    }
    assert(release.reduction_db == 0 && release.gain_db == 0);
    for (int i = 0; i < 192; i++)
        in[i] = 100;
    limiter_process(&release, in, out, 0);
    for (int i = 0; i < 192; i++)
        in[i] = 0;
    limiter_process(&release, in, out, 0);
    assert(release.gain_db == 0);
    for (int i = 0; i < 192; i++)
        in[i] = .05f;
    limiter_process(&release, in, out, 0);
    for (int i = 0; i < 192; i++)
        assert(out[i] == in[i]);
    printf("limiter release PASS overload_release=next_quiet_block quiet_blocks=500 "
           "silence_to_speech=immediate\n");
    printf("limiter PASS attacks=10000 peak=%.9f ceiling=%.9f max_command_gain_rise_db=%.9f "
           "faults=%llu\n",
           max, s.ceiling, maxrise, (unsigned long long)total_faults);
    return 0;
}
