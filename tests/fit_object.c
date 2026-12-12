/* Offline driver for the same core-fit.o linked into earshot-out.
 * Binary stdin: frame count in 96-frame blocks, L and R six-band inputs,
 * then interleaved float stereo. Nothing can reach a sound device. */
#include "../core/fit.h"
#include <stdint.h>
#include <stdio.h>

int main(void) {
    uint32_t count;
    double loss[2][6];
    static Fit state[2];
    float input[ES_SAMPLES], out[ES_SAMPLES];
    if (fread(&count, sizeof(count), 1, stdin) != 1 || !count || count > 10000 ||
        fread(loss, sizeof(loss), 1, stdin) != 1)
        return 2;
    for (int path = 0; path < 2; ++path) {
        Fit *s = state + path;
        if (fit_init(s, loss[0], loss[1]))
            return 3;
        s->bypass = 0;
        s->reference = path;
        if (path)
            for (int e = 0; e < 2; ++e)
                fit_reference_design(loss[e], s->taps[e]);
        if (fwrite(s->taps, sizeof(s->taps), 1, stdout) != 1)
            return 4;
    }
    for (unsigned i = 0; i < count; ++i) {
        if (fread(input, sizeof(input), 1, stdin) != 1)
            return 5;
        for (int path = 0; path < 2; ++path) {
            fit_process(state + path, input, out);
            if (state[path].faults || fwrite(out, sizeof(out), 1, stdout) != 1)
                return 6;
        }
    }
    return getchar() != EOF || ferror(stdin) || fflush(stdout) != 0 ? 7 : 0;
}
