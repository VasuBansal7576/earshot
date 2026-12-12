#ifndef EARSHOT_COHERENCE_H
#define EARSHOT_COHERENCE_H
#include "alternating.h"
#include "safety.h"
#include <string.h>

/* A second, causal look at short beeps and alternating notes. A stationary
 * sinusoid rotates by a fixed angle each hop. Compare successive complex
 * projections, including *both* ears separately so interaural phase cannot
 * cancel a real tone. No samples beyond the current hop are examined. */
enum { PHASE_BINS = 7, PHASE_FRAMES = 6 };
typedef struct {
    double re[2], im[2], energy;
} Projection;
typedef struct {
    double basis[PHASE_BINS][ES_FRAMES][2];
    Projection z[PHASE_BINS][PHASE_FRAMES];
    double power[PHASE_FRAMES];
    unsigned head, frames;
    unsigned short notes[256], cues[256], pairs[256], candidates[256];
    float recent[4][ES_SAMPLES];
    int quick_hz, previous_hz;
    NoteHistory history;
    int alternating_now;
    unsigned pos;
} ToneTracker;

static inline void tone_init(ToneTracker *t) {
    *t = (ToneTracker){0};
    notes_init(&t->history);
    for (unsigned k = 0; k < PHASE_BINS; k++) {
        int bin = k < 4 ? (int)k + 4 : (int)k + 14;
        for (int i = 0; i < ES_FRAMES; i++) {
            double p = 2 * ES_PI * i / ES_FRAMES, w = .5 - .5 * cos(p);
            t->basis[k][i][0] = w * cos(p * bin);
            t->basis[k][i][1] = -w * sin(p * bin);
        }
    }
}
/* A loud device often has a second harmonic. A short matched check
 * needs coherent energy at twice the measured frequency as well as at
 * the fundamental. Do not sum the two ears before measuring power. */
static inline int overtones(const ToneTracker *t, int cursor, double freq) {
    double angle = 2 * ES_PI * freq / ES_RATE;
    double a = cos(angle), b = sin(angle), c = 1, d = 0;
    double re[2] = {0}, im[2] = {0}, h[2] = {0}, g[2] = {0}, total = 1e-16;
    for (int j = 0; j < 4; j++) {
        const float *x = t->recent[(cursor + j) & 3];
        for (int i = 0; i < ES_FRAMES; i++) {
            double u = c * c - d * d, v = 2 * c * d;
            for (int e = 0; e < 2; e++) {
                double s = x[i * 2 + e];
                total += s * s;
                re[e] += c * s;
                im[e] += d * s;
                h[e] += u * s;
                g[e] += v * s;
            }
            double p = c * a - d * b;
            d = c * b + d * a;
            c = p;
        }
    }
    double main = 0, second = 0;
    for (int e = 0; e < 2; e++) {
        main += re[e] * re[e] + im[e] * im[e];
        second += h[e] * h[e] + g[e] * g[e];
    }
    return main > total * 11 && second > main * .016 && second < main * .14;
}
static inline void tones(ToneTracker *t, const float *x) {
    t->alternating_now = 0;
    t->previous_hz = t->quick_hz;
    t->quick_hz = 0;
    for (int i = 0; i < ES_SAMPLES; i++) {
        if (!isfinite(x[i])) {
            /* A single invalid hop must not become part of a later pattern. */
            notes_init(&t->history);
            t->frames = 0;
            t->pos = 0;
            memset(t->cues, 0, sizeof(t->cues));
            memset(t->notes, 0, sizeof(t->notes));
            memset(t->pairs, 0, sizeof(t->pairs));
            memset(t->candidates, 0, sizeof(t->candidates));
            return;
        }
    }
    memcpy(t->recent[t->pos & 3], x, ES_SAMPLES * sizeof(float));
    unsigned h = t->head;
    t->head = (h + 1) % PHASE_FRAMES;
    if (t->frames < 512)
        ++t->frames;
    double power = 0, best[2] = {0}, weak = 0;
    t->candidates[t->pos] = 0;
    int match[2] = {0};
    for (int i = 0; i < ES_SAMPLES; i++)
        power += (double)x[i] * x[i];
    t->power[h] = power;
    double room = 1e-12;
    for (int i = 0; i < PHASE_FRAMES; i++)
        room += t->power[i];
    for (int k = 0; k < PHASE_BINS; k++) {
        Projection *p = &t->z[k][h];
        *p = (Projection){0};
        for (int i = 0; i < ES_FRAMES; i++) {
            for (int e = 0; e < 2; e++) {
                p->re[e] += t->basis[k][i][0] * x[i * 2 + e];
                p->im[e] += t->basis[k][i][1] * x[i * 2 + e];
            }
        }
        for (int e = 0; e < 2; e++)
            p->energy += p->re[e] * p->re[e] + p->im[e] * p->im[e];
        if (k < 4) {
            for (int e = 0; e < 2; e++) {
                double *z = t->history.slot[t->pos & 15][k][e];
                z[0] = p->re[e];
                z[1] = p->im[e];
            }
        }
        if (p->energy < 1e-8)
            continue;
        if (k >= 4 && t->frames >= 4 && !t->quick_hz) {
            double re = 0, im = 0, aa = 0, bb = 0;
            for (int j = 1; j < 4; j++) {
                Projection *a = &t->z[k][(h + PHASE_FRAMES + j - 4) % PHASE_FRAMES];
                Projection *b = &t->z[k][(h + PHASE_FRAMES + j - 3) % PHASE_FRAMES];
                aa += a->energy;
                bb += b->energy;
                for (int e = 0; e < 2; e++) {
                    re += b->re[e] * a->re[e] + b->im[e] * a->im[e];
                    im += b->im[e] * a->re[e] - b->re[e] * a->im[e];
                }
            }
            if (aa * bb > 1e-18 && re * re + im * im > .94 * aa * bb &&
                aa + p->energy > room * .24) {
                double f = (k + 14 + atan2(im, re) / (2 * ES_PI)) * ES_RATE / ES_FRAMES;
                if (f >= 2920 && f <= 3290 && overtones(t, t->pos + 1, f))
                    t->quick_hz = (int)(f + .5);
            }
        }
        if (t->frames < PHASE_FRAMES)
            continue;
        double re = 0, im = 0, aa = 0, bb = 0;
        for (int j = 1; j < PHASE_FRAMES; j++) {
            Projection *a = &t->z[k][(t->head + j - 1) % PHASE_FRAMES];
            Projection *b = &t->z[k][(t->head + j) % PHASE_FRAMES];
            aa += a->energy;
            bb += b->energy;
            for (int e = 0; e < 2; e++) {
                re += b->re[e] * a->re[e] + b->im[e] * a->im[e];
                im += b->im[e] * a->re[e] - b->re[e] * a->im[e];
            }
        }
        int high = k >= 4;
        double energy = aa + p->energy;
        /* A weak pulse need not be credible on its own. Track it only
         * as part of a frequency-matched cadence. */
        if (high && energy > weak && energy > room * .04 && aa * bb > 1e-18 &&
            re * re + im * im > .52 * aa * bb) {
            double f = (k + 14 + atan2(im, re) / (2 * ES_PI)) * ES_RATE / ES_FRAMES;
            if (f > 2900 && f < 3300) {
                t->candidates[t->pos] = (int)(f + .5);
                weak = energy;
            }
        }
        if (energy < room * (high ? .17 : .20) || energy <= best[high] ||
            re * re + im * im < (high ? .93 : .90) * aa * bb || aa * bb < 1e-18)
            continue;
        int bin = high ? k + 14 : k + 4;
        double hz = (bin + atan2(im, re) / (2 * ES_PI)) * ES_RATE / ES_FRAMES;
        if (high ? (hz < 2920 || hz > 3290) : (hz < 565 || hz > 1100))
            continue;
        best[high] = energy;
        match[high] = (int)(hz + .5);
    }
    NoteHistory *s = &t->history;
    s->energy[t->pos & 15] = power;
    if ((t->pos & 3) == 3) {
        s->lines[s->pos] = ridges(s);
        s->pos = (s->pos + 1) & 63;
        if (s->age < 64)
            s->age++;
        t->alternating_now = two_tone(s);
    }
    t->notes[t->pos] = match[0];
    t->cues[t->pos] = match[1];
    t->pos = (t->pos + 1) & 255;
}

static inline int tone_count(const unsigned short *ring, unsigned pos, int lag, int span, int pitch,
                             int width) {
    int count = 0;
    for (int j = 0; j < span; j++) {
        int f = ring[(pos + 255 - lag - j) & 255];
        if (f && f >= pitch - width && f <= pitch + width)
            ++count;
    }
    return count;
}
static inline int alternating(const ToneTracker *t) {
    if (t->alternating_now)
        return 1;
    int hz = t->notes[(t->pos + 255) & 255];
    if (!hz || t->frames < 100 || tone_count(t->notes, t->pos, 0, 21, hz, 15) < 14)
        return 0;
    /* Require the first note to recur after a distinct second plateau.
     * Allow missing frames, but not a steady note or one isolated jump. */
    for (int period = 45; period <= 70; period += 5) {
        int mid = t->notes[(t->pos + 255 - period) & 255];
        if (mid < 565 || fabs((double)mid - hz) < 150 || fabs((double)mid - hz) > 320 ||
            fabs(fmax(mid, hz) / fmin(mid, hz) - 4. / 3.) > .065)
            continue;
        if (tone_count(t->notes, t->pos, period - 13, 28, mid, 13) >= 20 &&
            tone_count(t->notes, t->pos, period - 20, 40, hz, 22) <= 3 &&
            tone_count(t->notes, t->pos, 2 * period - 15, 30, hz, 17) >= 17)
            return 1;
    }
    return 0;
}
static inline int coherent_beep(const ToneTracker *t) {
    int hz = t->cues[(t->pos + 255) & 255];
    int f = t->candidates[(t->pos + 255) & 255];
    /* Three weak pulses may open the lane. Only name a four-pulse
     * pattern after the fourth note. */
    if (f && tone_count(t->candidates, t->pos, 0, 11, f, 9) >= 6 &&
        tone_count(t->candidates, t->pos, 16, 10, f, 15) <= 2 &&
        tone_count(t->candidates, t->pos, 31, 15, f, 10) >= 7 &&
        tone_count(t->candidates, t->pos, 48, 10, f, 15) <= 2 &&
        tone_count(t->candidates, t->pos, 64, 16, f, 10) >= 6)
        return 1;
    return hz && (tone_count(t->cues, t->pos, 0, 9, hz, 8) >= 7 ||
                  tone_count(t->pairs, t->pos, 0, 5, hz, 8) >= 3);
}
static inline int short_alarm(const ToneTracker *t) {
    unsigned p = t->pos;
    int hz = t->candidates[(p + 255) & 255];
    if (!hz || t->frames < 105 || tone_count(t->candidates, p, 0, 14, hz, 16) < 3)
        return 0;
    for (int stride = 31; stride <= 36; stride++) {
        int good = 1;
        for (int j = 1; j < 4 && good; j++) {
            int lag = j * stride;
            good = tone_count(t->candidates, p, lag, 14, hz, 16) >= 5 &&
                   tone_count(t->candidates, p, lag - 16, 10, hz, 16) <= 2;
        }
        if (good)
            return 1;
    }
    return 0;
}
#endif
