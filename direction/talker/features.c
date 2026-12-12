/* Single-request log-Mel features. The Kaldi-compatible reference is in models/voice.py.
 * First decimate and interpolate by two to compare in the same speech band.
 * No model weights, training clips, identity records or framework memory are embedded.
 */
#include "features.h"
#include <float.h>
#include <math.h>
#include <string.h>
enum { SIZE = 512, BINS = SIZE / 2, HALF = 20 };
static const double TAU = 6.2831853071795864769;
/* Symmetric FIR, Kaiser beta 5, 41 taps, normalized DC, cutoff 4 kHz.
 * Even offsets from the center are zero except the center itself. */
static const float tap[HALF + 1] = {
    [0] = .500258735298f,    [1] = .31670034568f,     [3] = -.100930197398f,
    [5] = .0552882839119f,   [7] = -.0343401798817f,  [9] = .0220231205741f,
    [11] = -.0139899732384f, [13] = .00855655900248f, [15] = -.00489483433929f,
    [17] = .00250896681215f, [19] = -.00105145877268f};
typedef struct {
    float real, imag;
} Complex;
static struct {
    float log_frequency[BINS], window[FRAME];
    int order[SIZE];
    Complex factor[BINS];
    float down[LIMIT / 2], signal[LIMIT];
    int initialized;
} work;

static void setup(void) {
    for (int k = 0; k < BINS; k++) {
        work.factor[k] = (Complex){(float)cos(TAU * k / SIZE), (float)-sin(TAU * k / SIZE)};
        work.log_frequency[k] = (float)(1127 * log1p(((double)SAMPLE_RATE * k / SIZE) / 700));
    }
    for (int k = 0; k < SIZE; k++) {
        int v = k, r = 0;
        for (int s = 1; s < SIZE; s <<= 1) {
            r = (r << 1) | (v & 1);
            v >>= 1;
        }
        work.order[k] = r;
    }
    for (int k = 0; k < FRAME; k++)
        work.window[k] = (float)(.54 - .46 * cos(TAU * k / (FRAME - 1)));
    work.initialized = 1;
}

static float gain(const float *x, int n) {
    double sum = 0;
    for (int i = 0; i < n; i++)
        sum += (double)x[i] * x[i];
    double scale = sqrt(sum / n);
    return scale >= 1e-5 && isfinite(scale) ? (float)(.055 / scale) : 0;
}

int normalize_level(float *x, int n) {
    if (n <= 0 || n > LIMIT)
        return 0;
    float factor = gain(x, n);
    if (!factor)
        return 0;
    for (int i = 0; i < n; i++)
        x[i] = fmaxf(-.49f, fminf(.49f, x[i] * factor));
    return 1;
}

static void band(const float *x, int n, float scale) {
    for (int i = 0; i < n; i += 2) {
        float v = tap[0] * (x[i] * scale);
        for (int j = 1; j < HALF; j += 2) {
            if (i - j >= 0)
                v += tap[j] * (x[i - j] * scale);
            if (i + j < n)
                v += tap[j] * (x[i + j] * scale);
        }
        work.down[i / 2] = v;
    }
    for (int i = 0; i < n; i += 2) {
        work.signal[i] = 65536 * tap[0] * work.down[i / 2];
        float v = 0;
        for (int j = 1; j < HALF; j += 2) {
            if (i + 1 - j >= 0)
                v += tap[j] * work.down[(i + 1 - j) / 2];
            if (i + 1 + j < n)
                v += tap[j] * work.down[(i + 1 + j) / 2];
        }
        work.signal[i + 1] = 65536 * v;
    }
}

static void transform(Complex *z) {
    for (int step = 1; step < SIZE; step *= 2) {
        for (int i = 0; i < SIZE; i += step * 2) {
            for (int j = 0; j < step; j++) {
                Complex a = z[i + j], b = z[i + j + step], t = work.factor[j * BINS / step];
                float re = b.real * t.real - b.imag * t.imag,
                      im = b.imag * t.real + b.real * t.imag;
                z[i + j] = (Complex){a.real + re, a.imag + im};
                z[i + j + step] = (Complex){a.real - re, a.imag - im};
            }
        }
    }
}

static void frame(const float *x, float *features) {
    Complex z[SIZE] = {0};
    double mean = 0;
    for (int i = 0; i < FRAME; i++)
        mean += x[i];
    float dc = (float)(mean / FRAME), last = x[0] - dc;
    for (int i = 0; i < FRAME; i++) {
        float current = x[i] - dc;
        z[work.order[i]].real = (current - .97f * last) * work.window[i];
        last = current;
    }
    transform(z);
    float sums[MEL] = {0};
    const float bottom = (float)(1127 * log1p(20. / 700));
    const float span = (float)((1127 * log1p(8000. / 700) - bottom) / (MEL + 1));
    /* Each FFT bin only overlaps its two adjacent Mel triangles. */
    for (int k = 1; k < BINS; k++) {
        const float position = (work.log_frequency[k] - bottom) / span;
        int b = (int)floorf(position);
        float power = z[k].real * z[k].real + z[k].imag * z[k].imag;
        float fraction = position - b;
        if (b > 0 && b <= MEL)
            sums[b - 1] += power * (1 - fraction);
        if (b >= 0 && b < MEL)
            sums[b] += power * fraction;
    }
    for (int i = 0; i < MEL; i++)
        features[i] = logf(fmaxf(FLT_EPSILON, sums[i]));
}

int speech_features(const float *x, int n, float *out) {
    if (n < FRAME || n > LIMIT || n % 2)
        return 0;
    if (!work.initialized)
        setup();
    float factor = gain(x, n);
    if (!factor)
        return 0;
    band(x, n, factor);
    int count = 1 + (n - FRAME) / HOP;
    double mean[MEL] = {0};
    for (int i = 0; i < count; i++) {
        frame(work.signal + i * HOP, out + i * MEL);
        for (int j = 0; j < MEL; j++)
            mean[j] += out[i * MEL + j];
    }
    for (int j = 0; j < MEL; j++) {
        float offset = (float)(mean[j] / count);
        for (int i = 0; i < count; i++)
            out[i * MEL + j] -= offset;
    }
    return count;
}
