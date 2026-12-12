/* C11 inference for the 4,027-parameter spatial filter in train.py.
 * One block is three 32-sample hops. All time context is causal, while
 * convolutions access neighboring frequencies within the current spectrum. */
#include "front.h"
#include "parameters.inc"
#include <math.h>
#include <string.h>

enum { N = 128, HOP = 32, BINS = 65 };
typedef struct {
    float r, i;
} Pair;
static float bound(float x, float a, float b) {
    return x < a ? a : (x > b ? b : x);
}
static float energy(Pair a) {
    return a.r * a.r + a.i * a.i;
}

static void fft(Pair x[N], int inverse) {
    unsigned j = 0;
    for (unsigned i = 1; i < N; ++i) {
        unsigned high = N / 2;
        while (j & high) {
            j ^= high;
            high >>= 1;
        }
        j ^= high;
        if (i < j) {
            Pair tmp = x[i];
            x[i] = x[j];
            x[j] = tmp;
        }
    }
    for (int length = 2; length <= N; length *= 2) {
        int half = length / 2;
        for (int start = 0; start < N; start += length) {
            for (int k = 0; k < half; ++k) {
                int t = k * N / length;
                float c = cosine[t], s = inverse ? sine[t] : -sine[t];
                Pair a = x[start + k], b = x[start + k + half];
                float r = c * b.r - s * b.i, i = s * b.r + c * b.i;
                x[start + k] = (Pair){a.r + r, a.i + i};
                x[start + k + half] = (Pair){a.r - r, a.i - i};
            }
        }
    }
}

static void observe(Front *state, const Pair *mid, const Pair *side, float out[BINS][16]) {
    const float decay[2] = {0.77880078307f, 0.96226871436f};
    float mean[3] = {0};
    for (int k = 0; k < BINS; ++k) {
        Pair m = mid[k], s = side[k];
        float a = energy(m), b = energy(s);
        const float stats[4] = {a + b, a - b, 2 * (m.r * s.r + m.i * s.i),
                                2 * (m.i * s.r - m.r * s.i)};
        float *x = out[k];
        x[0] = k / 32.f - 1;
        for (int span = 0; span < 3; ++span) {
            const float *values = stats;
            if (span) {
                float *history = state->memory[span - 1][k];
                float d = decay[span - 1];
                for (int j = 0; j < 4; ++j)
                    history[j] = history[j] * d + (1 - d) * stats[j];
                values = history;
            }
            const float total = 1e-12f + values[0];
            for (int j = 1; j < 4; ++j)
                x[4 * span + j] = values[j] / total;
            x[4 * span + 4] = total;
            mean[span] += values[0];
        }
        x[13] = fabsf(x[2]);
        x[14] = fabsf(x[3]);
        x[15] = bound(.33f * logf(x[4] / x[12]), -2, 2);
    }
    for (int span = 0; span < 3; span++) {
        float average = 1e-12f + mean[span] / BINS;
        for (int k = 0; k < BINS; k++) {
            float *p = &out[k][4 * span + 4];
            *p = bound(.2f * logf(*p / average), -2, 2);
        }
    }
}

/* Channel-last tensors keep the inner loop contiguous for both Neon and
 * Wasm SIMD. Zero padding is applied only along the frequency dimension. */
static inline void layer(const float *restrict src, float *restrict dest, const float *weights,
                         const float *bias, int width, int inputs, int outputs, int residual) {
    int radius = width / 2;
    for (int k = 0; k < BINS; k++) {
        float *x = dest + k * outputs;
        memcpy(x, bias, outputs * sizeof(float));
        int start = k < radius ? radius - k : 0;
        int end = k + radius >= BINS ? BINS - k + radius : width;
        const float *row = src + (k + start - radius) * inputs;
        const float *w = weights + start * inputs * outputs;
        for (int pos = 0; pos < (end - start) * inputs; pos++, w += outputs)
            for (int j = 0; j < outputs; j++)
                x[j] += row[pos] * w[j];
        if (residual)
            for (int j = 0; j < outputs; j++)
                x[j] += src[k * inputs + j];
        if (width > 1)
            for (int j = 0; j < outputs; j++)
                if (x[j] < 0)
                    x[j] = 0;
    }
}

static void hop(Front *state, const float *in, float *out) {
    Pair mid[N], side[N], result[N];
    float feat[BINS][16], a[BINS][20], b[BINS][20], masks[BINS][3];
    for (int ear = 0; ear < 2; ear++) {
        float *h = state->history[ear];
        memmove(h, h + HOP, (N - HOP) * sizeof(float));
        for (int j = 0; j < HOP; j++)
            h[N - HOP + j] = in[2 * j + ear];
    }
    for (int i = 0; i < N; i++) {
        float left = state->history[0][i] * analysis_window[i];
        float right = state->history[1][i] * analysis_window[i];
        mid[i] = (Pair){.5f * (left + right), 0};
        side[i] = (Pair){.5f * (left - right), 0};
    }
    fft(mid, 0);
    fft(side, 0);
    observe(state, mid, side, feat);
    layer(&feat[0][0], &a[0][0], first_w, first_b, 3, 16, 20, 0);
    layer(&a[0][0], &b[0][0], second_w, second_b, 5, 20, 20, 1);
    layer(&b[0][0], &feat[0][0], third_w, third_b, 3, 20, 16, 0);
    layer(&feat[0][0], &masks[0][0], head_w, head_b, 1, 16, 3, 0);
    float original = 0, removed = 0, lateral = 0;
    for (int k = 0; k < BINS; k++) {
        float u = 1.05f / (1 + expf(-masks[k][0]));
        float v = .85f * tanhf(masks[k][1]), w = .85f * tanhf(masks[k][2]);
        Pair m = mid[k], s = side[k];
        result[k] = (Pair){u * m.r + v * s.r - w * s.i, u * m.i + v * s.i + w * s.r};
        original += energy(m);
        removed += energy((Pair){result[k].r - m.r, result[k].i - m.i});
        lateral += energy(s);
    }
    state->input_energy = .95f * state->input_energy + .05f * original;
    state->residual_energy = .95f * state->residual_energy + .05f * removed;
    state->side_energy = .95f * state->side_energy + .05f * lateral;
    float total = state->input_energy + 1e-9f;
    float mix = bound((state->residual_energy / total - .025f) / .125f, 0, 1) *
                bound(state->side_energy / total * 400, 0, 1);
    state->strength = mix = mix * mix * (3 - 2 * mix);
    for (int k = 0; k < BINS; k++) {
        result[k].r = mid[k].r + mix * (result[k].r - mid[k].r);
        result[k].i = mid[k].i + mix * (result[k].i - mid[k].i);
        if (k > 0 && k < N / 2)
            result[N - k] = (Pair){result[k].r, -result[k].i};
    }
    result[0].i = result[N / 2].i = 0;
    fft(result, 1);
    for (int j = 0; j < HOP; j++) {
        float emit = state->overlap[j] + result[j + 32].r * dual_window[j + 32] / N;
        state->overlap[j] = state->overlap[j + 32] + result[j + 64].r * dual_window[j + 64] / N;
        state->overlap[j + 32] = result[j + 96].r * dual_window[j + 96] / N;
        out[j] = state->primed < 2 ? 0 : bound(emit, -1, 1);
    }
    if (state->primed < 2)
        ++state->primed;
}

void front_reset(Front *state) {
    memset(state, 0, sizeof(*state));
}
int front_block(Front *state, const float stereo[192], float estimate[96]) {
    for (int i = 0; i < 192; i++)
        if (!isfinite(stereo[i]) || fabsf(stereo[i]) > 1) {
            front_reset(state);
            memset(estimate, 0, 96 * sizeof(float));
            return -1;
        }
    for (int i = 0; i < 3; i++)
        hop(state, stereo + 2 * i * HOP, estimate + i * HOP);
    return 0;
}
