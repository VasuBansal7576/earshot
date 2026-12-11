#include "safety.h"
#include <stdlib.h>
#include <string.h>
static void fft(const Safety *s, double *re, double *im) {
    for (unsigned i = 1, j = 0; i < 256; i++) {
        unsigned bit = 128;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j ^= bit;
        if (i < j) {
            double t = re[i];
            re[i] = re[j];
            re[j] = t;
        }
    }
    for (int len = 2; len <= 256; len *= 2)
        for (int start = 0; start < 256; start += len)
            for (int j = 0; j < len / 2; j++) {
                int k = j * 256 / len, a = start + j, b = a + len / 2;
                double r = s->tw_re[k] * re[b] - s->tw_im[k] * im[b],
                       v = s->tw_re[k] * im[b] + s->tw_im[k] * re[b];
                re[b] = re[a] - r;
                im[b] = im[a] - v;
                re[a] += r;
                im[a] += v;
            }
}
void safety_state_init(Safety *s, int horn) {
    memset(s, 0, sizeof(*s));
    s->enable_horn = !!horn;
    for (int i = 0; i < 256; i++)
        s->window[i] = .5 - .5 * cos(2 * ES_PI * i / 255);
    for (int i = 0; i < 128; i++) {
        s->tw_re[i] = cos(2 * ES_PI * i / 256);
        s->tw_im[i] = -sin(2 * ES_PI * i / 256);
    }
}
/* Matched timing windows retain partial masked pulses, rather than requiring
 * every 6 ms frame to remain tonal. All window sizes and scales are bounded. */
static double alarm_window(const Safety *s, double lag, double half, double *bin) {
    int center = (int)(lag / .006 + .5), width = (int)(half / .006 + .5);
    double sum = 0, pitch = 0;
    for (int j = -width; j <= width; j++) {
        int delay = center + j;
        if (delay < 0)
            delay = 0;
        unsigned at = (s->alarm_pos + 767 - (unsigned)delay) % 768;
        double gate = s->alarm_gate[at];
        sum += gate;
        pitch += gate * s->alarm_bin[at];
    }
    *bin = sum > 0 ? pitch / sum : 0;
    return sum / (2 * width + 1);
}
static int alarm_template(const Safety *s, int co) {
    int pulses = co ? 4 : 3;
    if (s->blocks < (co ? 130u : 610u))
        return 0;
    for (int k = 0; k < 3; k++) {
        double scale = .94 + .06 * k, on_sum = 0, on_min = 1, off_sum = 0, lo = 1e9, hi = 0;
        for (int j = 0; j < 4; j++)
            if (j < pulses) {
                double bin, lag = co ? (.10 + .20 * j) * scale : (1.45 + 1.0 * j) * scale;
                double value = alarm_window(s, lag, (co ? .024 : .12) * scale, &bin);
                on_sum += value;
                on_min = fmin(on_min, value);
                if (value > .15) {
                    lo = fmin(lo, bin);
                    hi = fmax(hi, bin);
                }
            }
        for (int j = 0; j < 3; j++) {
            double bin, lag = co ? (.20 + .20 * j) * scale : (j < 2 ? (1.95 + j) * scale : .35);
            off_sum += alarm_window(s, lag, co ? .024 : (j < 2 ? .12 : .25), &bin);
        }
        double bin;
        off_sum += alarm_window(s, co ? .018 : .90, co ? .012 : .12, &bin);
        if (on_min > (co ? .15 : .40) && on_sum / pulses > (co ? .60 : .72) &&
            off_sum / 4 < (co ? .30 : .22) && hi - lo < 100)
            return 1;
    }
    return 0;
}
SafetyResult safety_state_process(Safety *s, const float *in) {
    int bad = 0;
    for (int i = 0; i < ES_FRAMES; i++) {
        for (int e = 0; e < 2; e++) {
            double x = in[2 * i + e];
            bad |= !isfinite(x);
            s->history[e][s->pos] = (float)es_clamp(es_finite(x), -100, 100);
        }
        s->pos = (s->pos + 1) % 256;
    }
    if (bad)
        s->faults++;
    double power[129] = {0};
    for (int e = 0; e < 2; e++) {
        double re[256], im[256] = {0};
        for (int i = 0; i < 256; i++)
            re[i] = s->history[e][(s->pos + i) % 256] * s->window[i];
        fft(s, re, im);
        for (int k = 1; k < 129; k++)
            power[k] += re[k] * re[k] + im[k] * im[k];
    }
    double band = 0, total = 1e-20;
    int peak = 8;
    for (int k = 2; k < 120; k++)
        total += power[k];
    for (int k = 8; k <= 30; k++) {
        band += power[k];
        if (power[k] > power[peak])
            peak = k;
    }
    double cluster = power[peak - 1] + power[peak] + power[peak + 1],
           tonality = cluster / fmax(band, 1e-20);
    double denom = power[peak - 1] - 2 * power[peak] + power[peak + 1];
    double frac = denom != 0 ? .5 * (power[peak - 1] - power[peak + 1]) / denom : 0;
    double pitch = 62.5 * (peak + es_clamp(frac, -.5, .5));
    int tonal = tonality > .52 && cluster / total > .09 && band > 1e-8;
    s->last_pitch = pitch;
    s->last_tonality = tonality;
    s->pitch[s->pitch_pos] = pitch;
    s->tonal[s->pitch_pos] = tonal;
    s->pitch_pos = (s->pitch_pos + 1) % 256;
    if (s->blocks < 1024)
        s->blocks++;
    /* History tests coherent modulation over 1.536 s. Count near-neighbour pitch
     * continuity to reject fragmented voiced speech and isolated transients. */
    int count = 0, smooth = 0, turns = 0, prev_dir = 0;
    double lo = 1e9, hi = 0, previous = 0;
    for (unsigned n = 0; n < 256; n++) {
        unsigned i = (s->pitch_pos + n) % 256;
        if (s->tonal[i]) {
            double f = s->pitch[i];
            count++;
            lo = fmin(lo, f);
            hi = fmax(hi, f);
            if (previous > 0) {
                double d = f - previous;
                if (fabs(d) < 95)
                    smooth++;
                int dir = d > 8 ? 1 : (d < -8 ? -1 : 0);
                if (dir && prev_dir && dir != prev_dir)
                    turns++;
                if (dir)
                    prev_dir = dir;
            }
            previous = f;
        } else
            previous = 0;
    }
    SafetyClass detected = SAFETY_NONE;
    if (count > 175 && smooth > count * .85 && hi - lo > 155 && hi - lo < 1100 && turns < 45)
        detected = SAFETY_SIREN;
    /* 2.75--3.45 kHz energy relative to adjacent bands; three-bin sum tolerates
     * off-bin devices and fractional Doppler. */
    int ap = 47;
    double ab = 1e-20, neighbor = 1e-20;
    for (int k = 40; k <= 58; k++) {
        ab += power[k];
        if (k >= 47 && k <= 53 && power[k] > power[ap])
            ap = k;
    }
    double ac = power[ap - 1] + power[ap] + power[ap + 1];
    for (int k = 34; k <= 66; k++)
        if (abs(k - ap) > 2)
            neighbor += power[k];
    double ratio = ac / neighbor;
    s->last_alarm_ratio = ratio;
    int alarm = ac / ab > .30 && ratio > .65 && ac / total > .001 && ac > 1e-8;
    s->alarm_gate[s->alarm_pos] = alarm;
    s->alarm_bin[s->alarm_pos] = ap * 62.5;
    s->alarm_pos = (s->alarm_pos + 1) % 768;
    if (alarm_template(s, 0))
        detected = SAFETY_SMOKE_T3;
    if (alarm_template(s, 1))
        detected = SAFETY_CO_T4;
    /* Optional conservative sustained fundamental + second-harmonic horn. */
    double horn = 0, harmonic = 0;
    for (int k = 6; k <= 8; k++)
        horn += power[k];
    for (int k = 12; k <= 16; k++)
        harmonic += power[k];
    if (s->enable_horn && horn / total > .2 && harmonic / total > .12) {
        if (s->horn_blocks < 1000)
            s->horn_blocks++;
    } else
        s->horn_blocks = 0;
    if (s->horn_blocks >= 50)
        detected = SAFETY_HORN;
    if (detected != SAFETY_NONE) {
        s->hold = 334;
        s->class_id = detected;
    } else if (s->hold)
        s->hold--;
    SafetyResult result = {s->hold > 0, s->hold ? s->class_id : SAFETY_NONE, s->hold};
    return result;
}
