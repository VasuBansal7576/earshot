/* Extended decoder for the four additional real/imaginary pairs in UW big5.
 * Reuse the existing single-head transform, recurrent layers and first pair.
 * Compiled together so matrix helpers and shapes remain private to the module. */
#include "../voice_speed/packed.c"
#include "../../models/agc.h"

#define API(name) __attribute__((export_name(#name)))
enum { HEADS = 5, EXTRA = 8, GROUPS = 4, CHANNELS = 32 };
static const uint8_t masks[GROUPS][HEADS] = {
    {2, 3, 13, 16, 17}, {0, 1, 4, 8, 9}, {5, 6, 10, 11, 12}, {7, 14, 15, 18, 19}};
static _Alignas(16) unsigned char bytes[4500000];
static EarModel net;
static Work scratch;
static float history[109000], before[CHANNELS][2][F], tail[HEADS - 1][64];
static float inputs[192], outputs[HEADS][96], bins[EXTRA][F];
static float kernels[CHANNELS][3][3][EXTRA], bias[EXTRA];
static EarshotAGC gain;
static float previous;
static int loaded, active;

API(weights_ptr) unsigned char *weights_ptr(void) {
    return bytes;
}
API(input_ptr) float *input_ptr(void) {
    return inputs;
}
API(output_ptr) float *output_ptr(void) {
    return &outputs[0][0];
}
API(label_at) int label_at(unsigned group, unsigned head) {
    if (group >= GROUPS || head >= HEADS)
        return -1;
    return masks[group][head];
}

API(reset_bank) void reset_bank(void) {
    active = 0;
    previous = 1;
    earshot_agc_init(&gain, .00517173);
    memset(history, 0, sizeof history);
    memset(before, 0, sizeof before);
    memset(tail, 0, sizeof tail);
    memset(inputs, 0, sizeof inputs);
    memset(outputs, 0, sizeof outputs);
    memset(bins, 0, sizeof bins);
    memset(&scratch, 0, sizeof scratch);
}

/* ear_init validates every numeric range in the extended table. Check the
 * exact element counts of the two additional entries before reading them. */
static const float *other(const char *key, uint64_t count) {
    for (uint32_t i = 0; i < net.nt; ++i) {
        const unsigned char *entry = bytes + 64 + 160 * i;
        if (!strncmp((const char *)entry, key, 112) && u64(entry + 144) == count)
            return (const float *)(bytes + net.payload) + u64(entry + 136);
    }
    return NULL;
}

API(load_bank) int load_bank(unsigned n) {
    loaded = 0;
    reset_bank();
    if (n != 4480008 || n > sizeof bytes || ear_init(&net, sizeof net, bytes, n) ||
        net.c != CHANNELS || net.k != 1 || net.ns != sizeof history / sizeof(float))
        return -1;
    const float *weights = other("other.weight", CHANNELS * EXTRA * 9);
    const float *extra = other("other.bias", EXTRA);
    if (!weights || !extra)
        return -2;
    memcpy(bias, extra, sizeof bias);
    for (int c = 0; c < CHANNELS; c++)
        for (int t = 0; t < 3; t++)
            for (int k = 0; k < 3; k++)
                for (int o = 0; o < EXTRA; o++)
                    kernels[c][t][k][o] = weights[((c * EXTRA + o) * 3 + 2 - t) * 3 + k];
    loaded = 1;
    return 0;
}

static float condition(const float *row, const uint8_t *labels, float shift) {
    float value = 0;
    for (int j = 0; j < HEADS; ++j)
        value += row[labels[j]];
    return value + shift;
}

/* Pick the five class indices for this pass and reset every previous frame. */
API(select_group) int select_group(unsigned group) {
    reset_bank();
    if (!loaded || group >= GROUPS)
        return -1;
    for (int layer = 1; layer < net.l; layer++) {
        char key[] = "tfgridnet.film_layers.film_layer_0";
        key[sizeof(key) - 2] = (char)('0' + layer);
        const float *aw = get(&net, key, ".a.weight"), *ab = get(&net, key, ".a.bias");
        const float *bw = get(&net, key, ".b.weight"), *bb = get(&net, key, ".b.bias");
        if (!aw || !ab || !bw || !bb)
            return -2;
        Block *b = &net.blocks[layer];
        for (int c = 0; c < CHANNELS; ++c) {
            b->a[c] = condition(aw + 20 * c, masks[group], ab[c]);
            b->b[c] = condition(bw + 20 * c, masks[group], bb[c]);
        }
    }
    active = 1;
    return 0;
}

/* One transposed convolution for the remaining eight outputs, then four
 * inverse transforms. Use the two *prior* frames saved before ear_step. */
static void decode(void) {
    for (int f = 0; f < F; f++) {
        v128_t first = wasm_v128_load(bias), second = wasm_v128_load(bias + 4);
        for (int c = 0; c < CHANNELS; c++)
            for (int t = 0; t < 3; t++)
                for (int k = 0; k < 3; k++) {
                    int q = f + 1 - k;
                    if (q < 0 || q >= F)
                        continue;
                    float x = t == 2 ? scratch.x[q * CHANNELS + c] : before[c][t][q];
                    const float *w = kernels[c][t][k];
                    first = vfmaq_n_f32(first, wasm_v128_load(w), x);
                    second = vfmaq_n_f32(second, wasm_v128_load(w + 4), x);
                }
        float acc[EXTRA];
        wasm_v128_store(acc, first);
        wasm_v128_store(acc + 4, second);
        for (int o = 0; o < EXTRA; o++)
            bins[o][f] = acc[o];
    }
    for (int h = 0; h < HEADS - 1; ++h) {
        float re[160], im[160];
        fourier(re, bins[2 * h], net.ir + 96, F, 160, 256);
        fourier(im, bins[2 * h + 1], net.ii + 96, F, 160, 256);
        for (int i = 0; i < 96; i++)
            outputs[h + 1][i] = (re[i] + im[i]) * net.win[i] + (i < 64 ? tail[h][i] : 0);
        for (int i = 0; i < 64; i++)
            tail[h][i] = (re[i + 96] + im[i + 96]) * net.win[i + 96];
    }
}

API(step_bank) int step_bank(void) {
    if (!active)
        return -1;
    for (int i = 0; i < 192; i++)
        if (!isfinite(inputs[i]) || fabsf(inputs[i]) > 1)
            return -2;
    float interleaved[192], planar[192];
    float now = (float)earshot_agc_process(&gain, inputs, interleaved);
    for (int i = 0; i < 96; ++i) {
        planar[i] = interleaved[2 * i];
        planar[96 + i] = interleaved[2 * i + 1];
    }
    memcpy(before, history + 320 + 4 * 2 * F, sizeof before);
    if (ear_step(&net, planar, history, outputs[0], history, &scratch))
        return -3;
    decode();
    for (int h = 0; h < HEADS; h++)
        for (int i = 0; i < 96; i++) {
            outputs[h][i] /= i < 64 ? previous : now;
            if (!isfinite(outputs[h][i]))
                return -4;
        }
    previous = now;
    return 0;
}
