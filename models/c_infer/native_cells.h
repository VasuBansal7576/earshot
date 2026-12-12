/* Optional single-thread AArch64 kernels for the fixed 64-unit streaming model.
 * Entry points and reference sums are in earshot.c. Nothing allocates in a hop.
 * No fast-math, quantization, persistent worker or vendor BLAS dependency. */
#ifndef EARSHOT_NATIVE_CELLS_H
#define EARSHOT_NATIVE_CELLS_H

typedef float32x4_t Quad;

static inline Quad exponential(Quad z) {
    const Quad one = vdupq_n_f32(1);
    z = vmaxq_f32(vdupq_n_f32(-86), vminq_f32(vdupq_n_f32(86), z));
    Quad n = vrndnq_f32(vmulq_n_f32(z, 1.44269504089f));
    Quad x = vfmaq_n_f32(vfmsq_n_f32(z, n, .693359375f), n, .00021219444005469f);
    Quad x2 = vmulq_f32(x, x);
    Quad a = vaddq_f32(one, x);
    Quad b = vfmaq_n_f32(vdupq_n_f32(.5f), x, 1.f / 6.f);
    Quad c = vfmaq_n_f32(vdupq_n_f32(1.f / 24.f), x, 1.f / 120.f);
    Quad d = vfmaq_n_f32(vdupq_n_f32(1.f / 720.f), x, 1.f / 5040.f);
    Quad polynomial = vfmaq_f32(vfmaq_f32(a, b, x2), vfmaq_f32(c, d, x2), vmulq_f32(x2, x2));
    int32x4_t scale = vshlq_n_s32(vaddq_s32(vcvtq_s32_f32(n), vdupq_n_s32(127)), 23);
    return vmulq_f32(polynomial, vreinterpretq_f32_s32(scale));
}
static inline Quad sigmoid(Quad x) {
    const Quad one = vdupq_n_f32(1);
    return vdivq_f32(one, vaddq_f32(one, exponential(vnegq_f32(x))));
}
static inline Quad tangent(Quad x) {
    const Quad one = vdupq_n_f32(1);
    Quad a = exponential(vmulq_n_f32(vabsq_f32(x), -2));
    Quad result = vdivq_f32(vsubq_f32(one, a), vaddq_f32(one, a));
    return vbslq_f32(vdupq_n_u32(0x80000000u), x, result);
}
static inline Quad gate(const float *x, const float *y, int i) {
    return vaddq_f32(vld1q_f32(x + i), vld1q_f32(y + i));
}
static inline void update_cell(const float *a, const float *b, float *h, float *c) {
    for (int i = 0; i < H; i += 4) {
        Quad input = sigmoid(gate(a, b, i));
        Quad forget = sigmoid(gate(a, b, H + i));
        Quad mix = tangent(gate(a, b, 2 * H + i));
        Quad output = sigmoid(gate(a, b, 3 * H + i));
        Quad next = vfmaq_f32(vmulq_f32(forget, vld1q_f32(c + i)), input, mix);
        vst1q_f32(c + i, next);
        vst1q_f32(h + i, vmulq_f32(output, tangent(next)));
    }
}

/* Each set of four rows shares a weight tile. The frequency-axis input
 * projections and the entire temporal recurrence can be batched this way. */
static void mv_four(float *restrict y, const float *x, const float *w, const float *b, int ni,
                    int no) {
    for (int o = 0; o < no; o += 16) {
        Quad s[4][4];
        for (int r = 0; r < 4; r++)
            for (int j = 0; j < 4; j++)
                s[r][j] = vld1q_f32(b + o + 4 * j);
        for (int i = 0; i < ni; i++) {
            const float *p = w + i * no + o;
            Quad block[4] = {vld1q_f32(p), vld1q_f32(p + 4), vld1q_f32(p + 8), vld1q_f32(p + 12)};
            for (int r = 0; r < 4; r++) {
                float v = x[r * ni + i];
                for (int j = 0; j < 4; j++)
                    s[r][j] = vfmaq_n_f32(s[r][j], block[j], v);
            }
        }
        for (int r = 0; r < 4; r++)
            for (int j = 0; j < 4; j++)
                vst1q_f32(y + r * no + o + 4 * j, s[r][j]);
    }
}
static void rows(float *y, const float *x, const float *w, const float *b, int ni, int no, int n) {
    int i = 0;
    for (; i + 4 <= n; i += 4)
        mv_four(y + i * no, x + i * ni, w, b, ni, no);
    for (; i < n; i++)
        mv(y + i * no, x + i * ni, w, b, ni, no);
}
static void four_cells(const Rnn *r, const float *x, float *h, float *c, int channels) {
    float a[4 * 4 * H], b[4 * 4 * H];
    mv_four(a, x, r->wi, r->bi, channels, 4 * H);
    mv_four(b, h, r->wh, r->bh, H, 4 * H);
    for (int i = 0; i < 4; i++)
        update_cell(a + i * 4 * H, b + i * 4 * H, h + i * H, c + i * H);
}

/* The recurrence along the frequency axis has a true serial dependency.
 * Repack once into 32-column panels so the hot loop reads contiguous bytes
 * instead of hopping by 1 KiB for each input. */
enum { PANEL = 32 };
static void pack_weights(float *tiles, const float *source) {
    for (int o = 0; o < 4 * H; o += PANEL)
        for (int i = 0; i < H; i++)
            memcpy(tiles + o * H + i * PANEL, source + i * 4 * H + o, PANEL * sizeof(float));
}
static inline void recurrent(float *restrict out, const float *input, const float *weights,
                             const float *bias) {
    for (int o = 0; o < 4 * H; o += PANEL) {
        Quad a[PANEL / 4];
        for (int k = 0; k < PANEL / 4; k++)
            a[k] = vld1q_f32(bias + o + k * 4);
        for (int i = 0; i < H; i++) {
            const float *p = weights + o * H + i * PANEL;
            for (int k = 0; k < PANEL / 4; k++)
                a[k] = vfmaq_n_f32(a[k], vld1q_f32(p + k * 4), input[i]);
        }
        for (int k = 0; k < PANEL / 4; k++)
            vst1q_f32(out + o + k * 4, a[k]);
    }
}
static void frequency(const Rnn *r, const float *weights, const float *x, float *output,
                      int channels, int n, int reverse) {
    float h[H] = {0}, c[H] = {0}, a[4 * 4 * H], b[4 * H];
    for (int done = 0; done < n; done += 4) {
        const int size = n - done < 4 ? n - done : 4;
        const int lo = reverse ? n - done - size : done;
        rows(a, x + lo * channels, r->wi, r->bi, channels, 4 * H, size);
        for (int k = 0; k < size; k++) {
            const int index = reverse ? size - 1 - k : k;
            recurrent(b, h, weights, r->bh);
            update_cell(a + index * 4 * H, b, h, c);
            memcpy(output + (lo + index) * 2 * H, h, H * sizeof(float));
        }
    }
}

/* Adjacent frequencies in analysis, adjacent times in synthesis. */
static void fourier(float *restrict out, const float *x, const float *matrix, int ni, int no,
                    int stride) {
    int o = 0;
    for (; o + 16 <= no; o += 16) {
        Quad a = vdupq_n_f32(0), b = a, c = a, d = a;
        for (int i = 0; i < ni; i++) {
            const float *p = matrix + stride * i + o;
            a = vfmaq_n_f32(a, vld1q_f32(p), x[i]);
            b = vfmaq_n_f32(b, vld1q_f32(p + 4), x[i]);
            c = vfmaq_n_f32(c, vld1q_f32(p + 8), x[i]);
            d = vfmaq_n_f32(d, vld1q_f32(p + 12), x[i]);
        }
        vst1q_f32(out + o, a);
        vst1q_f32(out + o + 4, b);
        vst1q_f32(out + o + 8, c);
        vst1q_f32(out + o + 12, d);
    }
    for (; o < no; o++) {
        float a = 0;
        for (int i = 0; i < ni; i++)
            a += x[i] * matrix[stride * i + o];
        out[o] = a;
    }
}
#endif
