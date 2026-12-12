/* Neural speech inference in an isolated worker. The checkpoint and input
 * buffers never leave this instance. No OS or file system imports. */
#include "../models/c_infer/earshot.h"
#include "../models/agc.h"
#include <stdint.h>
#include <string.h>

#define PUBLIC(name) __attribute__((export_name(#name)))
#ifdef EAR_TILED_BROWSER
/* One 64 by 256 float matrix per layer and direction, copied once. */
#define MODEL_BYTES (8192 + 6 * 2 * 64 * 256 * sizeof(float))
#else
#define MODEL_BYTES 8192
#endif
static _Alignas(16) unsigned char blob[4500000], work[160000], model[MODEL_BYTES];
static float state[110000], input[192], output[96];
static EarshotAGC agc;
static float previous_gain;
static int ready;

PUBLIC(weights_ptr) unsigned char *weights_ptr(void) { return blob; }
PUBLIC(input_ptr) float *input_ptr(void) { return input; }
PUBLIC(output_ptr) float *output_ptr(void) { return output; }

PUBLIC(reset_voice)
void reset_voice(void) {
    memset(state, 0, sizeof state);
    memset(input, 0, sizeof input);
    memset(output, 0, sizeof output);
    memset(work, 0, sizeof work);
    earshot_agc_init(&agc, .00517173);
    previous_gain = 1;
}

PUBLIC(load_voice)
int load_voice(unsigned n) {
    ready = 0;
    if (n > sizeof blob || ear_model_bytes() > sizeof model) return -1;
    int rc = ear_init(model, sizeof model, blob, n);
    if (rc) return rc;
    const EarModel *m = (const EarModel *)model;
    if (ear_state_floats(m) > sizeof state / sizeof *state ||
        ear_workspace_bytes(m) > sizeof work) return -10;
    reset_voice();
    ready = 1;
    return 0;
}

PUBLIC(estimate)
int estimate(int planar_reference) {
    if (!ready) return -1;
    float pair[192], planar[192];
    float gain = 1;
    if (!planar_reference) {
        gain = (float)earshot_agc_process(&agc, input, pair);
        for (int i = 0; i < 96; i++) {
            planar[i] = pair[2*i];
            planar[i+96] = pair[2*i+1];
        }
    }
    int rc = ear_step((EarModel *)model, planar_reference ? input : planar,
                      state, output, state, work);
    if (rc) return rc;
    for (int i = 0; i < 96; i++) {
        output[i] /= i < 64 ? previous_gain : gain;
        if (!isfinite(output[i])) return -2;
    }
    previous_gain = gain;
    return 0;
}
