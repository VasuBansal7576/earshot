#include "ladder.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    Ladder s;
    ladder_init(&s);
    LadderBlock b;
    float raw[192], big[96], small[96];
    uint32_t rng = 9;
    double maxjump = 0, last = 0, phase = 0;
    unsigned switches = 0;
    for (uint64_t block = 0; block < 10000; block++) {
        for (int i = 0; i < 96; i++) {
            double x = .2 * sin(phase);
            phase += 2 * ES_PI * 220 / 16000;
            raw[2 * i] = (float)x;
            raw[2 * i + 1] = (float)(x * .8);
            big[i] = (float)(.18 * sin(phase - 2 * ES_PI * 220 * 65 / 16000));
            small[i] = big[i] * .9f;
        }
        rng = 1664525 * rng + 1013904223;
        AIResult a = {big, block, 100, (rng & 0x10000000) != 0},
                 c = {small, block, 100, (rng & 0x20000000) != 0};
        ladder_process(&s, raw, &a, &c, block, 101, &b);
        if (b.switched)
            switches++;
        for (int i = 0; i < 96; i++) {
            double y = b.ai[i] + b.bypass[2 * i];
            if (block > 2)
                maxjump = fmax(maxjump, fabs(y - last));
            last = y;
        }
    }
    assert(maxjump < .04);
    /* Stale, late and nonfinite results must all fall back. */
    AIResult a = {big, 1, 0, 1}, c = {small, 10000, 103, 1};
    ladder_process(&s, raw, &a, &c, 10000, 101, &b);
    assert(b.step == RAW);
    a.sequence = 10001;
    a.done_ns = 0;
    big[3] = NAN;
    ladder_process(&s, raw, &a, NULL, 10001, 101, &b);
    assert(b.step == RAW);
    printf("ladder PASS random_blocks=10000 switches=%u max_adjacent_jump=%.9f threshold=0.040 "
           "stale_late_nonfinite=pass\n",
           switches, maxjump);
    return 0;
}
