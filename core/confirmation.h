#ifndef EARSHOT_CONFIRMATION_H
#define EARSHOT_CONFIRMATION_H
#include "coherence.h"
#include "safety.h"
#include <stdlib.h>
/* Require a coherent harmonic pair. Whistles and kettles may fool a pitch
 * tracker, but isolated notes rarely have a stable second harmonic. */
typedef struct {
    unsigned siren[128], beep[128], pos, siren_total, beep_total, hold, tone_hold;
    SafetyClass active;
    unsigned beep_run, narrow[128], narrow_total;
    unsigned short low[512];
    unsigned low_pos, low_age;
    unsigned strong_run;
    double last_tone;
    int next_co_hz;
    unsigned co_age;
    ToneTracker tracker;
} Confirmation;

/* Bounded two-bin DFT over the existing window, independently for each ear.
 * Reuse the oscillator for twice the frequency. */
static inline int harmonic(const Safety *s, double hz, double minimum) {
    double a = 2 * ES_PI * hz / ES_RATE, c = cos(a), d = sin(a), x = 1, y = 0;
    double re[2] = {0}, im[2] = {0}, hr[2] = {0}, hi[2] = {0}, power = 1e-16;
    for (unsigned i = 0; i < 256; i++) {
        unsigned j = (s->pos + i) & 255;
        double u = x * x - y * y, v = 2 * x * y;
        for (unsigned e = 0; e < 2; e++) {
            double z = s->history[e][j] * s->window[i];
            re[e] += z * x;
            im[e] += z * y;
            hr[e] += z * u;
            hi[e] += z * v;
            power += z * z;
        }
        double tmp = x * c - y * d;
        y = x * d + y * c;
        x = tmp;
    }
    double first = 0, second = 0;
    for (unsigned e = 0; e < 2; e++) {
        first += re[e] * re[e] + im[e] * im[e];
        second += hr[e] * hr[e] + hi[e] * hi[e];
    }
    return first > 1e-7 && first > minimum * power && second > .010 * first && second < .46 * first;
}
/* Some devices have almost no second harmonic. Accept a smoothly
 * sweeping dominant pitch, or a complete high-frequency cadence, too. */
static inline int smooth_sweep(const Safety *s) {
    double f[32], lo = 2000, hi = 0;
    unsigned n = 0;
    for (unsigned group = 0; group < 32; group++) {
        double sum = 0, min = 2000, max = 0;
        unsigned count = 0;
        for (unsigned i = 0; i < 6; i++) {
            unsigned j = (s->pitch_pos + 64 + 6 * group + i) & 255;
            if (!s->tonal[j])
                continue;
            double hz = s->pitch[j];
            sum += hz;
            count++;
            min = fmin(min, hz);
            max = fmax(max, hz);
        }
        if (count < 5 || max - min > 250)
            continue;
        f[n] = sum / count;
        lo = fmin(lo, f[n]);
        hi = fmax(hi, f[n]);
        n++;
    }
    if (n < 26 || hi - lo < 250 || hi - lo > 900)
        return 0;
    unsigned low = 0, high = 0, mid = 0;
    for (unsigned i = 0; i < n; i++) {
        if (i && fabs(f[i] - f[i - 1]) > 292)
            return 0;
        if (f[i] < lo + 80)
            low++;
        else if (f[i] > hi - 80)
            high++;
        else
            mid++;
    }
    return low >= 5 && high >= 5 && mid >= 7;
}
/* The frozen detector covers high-pitched alarms. Low-frequency devices need
 * a separate cadence check. Count short on/off windows in the same 6 ms
 * clock as the audio. A sustained 520 Hz musical note must stay closed. */
static inline int low_window(const Confirmation *c, int lag, int radius, int pitch) {
    int n = 0;
    for (int i = -radius; i <= radius; i++) {
        int measured = c->low[(c->low_pos + 511u - (unsigned)(lag + i)) & 511u];
        if (measured && (!pitch || (measured >= pitch - 12 && measured <= pitch + 12)))
            ++n;
    }
    return n;
}
static inline int low_cadence(Confirmation *c, const Safety *s) {
    unsigned i = (s->pitch_pos + 255) & 255;
    double hz = s->pitch[i];
    int low = s->tonal[i] && hz >= 480 && hz <= 560 && s->last_tonality > .72;
    int pitch = (int)(hz + .5);
    c->low[c->low_pos] = low ? (unsigned short)pitch : 0;
    c->low_pos = (c->low_pos + 1) & 511;
    if (c->low_age < 512)
        c->low_age++;
    if (!low)
        return 0;
    for (int interval = 31; interval <= 36; interval++) {
        if (c->low_age < 3u * interval + 10)
            continue;
        int ok = 1;
        for (int j = 0; j < 4 && ok; j++) {
            int on = 5 + j * interval;
            ok = low_window(c, on, 4, pitch) >= 7;
            if (j < 3 && ok)
                ok = low_window(c, on + interval / 2, 4, 0) <= 2;
        }
        if (ok)
            return SAFETY_CO_T4;
    }
    /* Two half-second notes give an early, unclassified cue. Keep
     * looking for the third before publishing a smoke-pattern label. */
    for (int interval = 156; interval <= 178; interval += 4) {
        if (c->low_age < (unsigned)(interval + 40))
            continue;
        if (low_window(c, 17, 16, pitch) < 29 || low_window(c, 17 + interval, 16, pitch) < 29 ||
            low_window(c, 17 + interval / 2, 16, 0) > 4)
            continue;
        if (c->low_age >= (unsigned)(interval * 2 + 34) &&
            low_window(c, 17 + 2 * interval, 16, pitch) >= 29 &&
            low_window(c, 17 + interval + interval / 2, 16, 0) <= 4)
            return SAFETY_SMOKE_T3;
        c->tone_hold = 334;
    }
    return 0;
}
/* Detect a coherent frequency sweep before a full modulation cycle.
 * Require a large displacement within the siren band and a smooth track.
 * A whistle with small vibrato, or a jump between notes, fails these tests. */
static inline int early_sweep(const Safety *s) {
    if (!s->tonal[(s->pitch_pos + 255) & 255])
        return 0;
    const unsigned widths[] = {20, 48};
    for (int w = 0; w < 2; w++) {
        unsigned width = widths[w], n = 0;
        double start = 0, last = 0, path = 0;
        for (unsigned k = 0; k < width; k++) {
            unsigned j = (s->pitch_pos + 256 - width + k) & 255;
            double f = s->pitch[j];
            if (!s->tonal[j] || f < 540 || f > 1700)
                continue;
            if (!n)
                start = f;
            else {
                double d = fabs(f - last);
                if (d > (w ? 45 : 116)) {
                    n = 0;
                    break;
                }
                path += d;
            }
            last = f;
            n++;
        }
        double span = fabs(last - start);
        if (n >= width - 2 && span > (w ? 146 : 270) && path < 1.35 * span)
            return 1;
    }
    return 0;
}

/* Fit a straight section of a sweep to one of the sub-dominant
 * spectral ridges. Missing frames are allowed. Reject isolated changes,
 * musical vibrato and tracks that jump between speech harmonics. */
static inline int rising_line(const Safety *s) {
    if (s->blocks < 64 || s->pitch_pos % 4)
        return 0;
    for (int k = 0; k < 12; k++) {
        const SirenTrack *tr = &s->tracks[k];
        if (tr->age < 48 || tr->missing > 1)
            continue;
        double sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
        int n = 0;
        for (int i = 0; i < 64; i++) {
            int p = (s->track_pos + 64 + i) & 127;
            double f = tr->frequency[p];
            if (tr->quality[p] < 2 || f < 550 || f > 1680)
                continue;
            sx += i;
            sy += f;
            sxx += i * i;
            sxy += i * f;
            syy += f * f;
            n++;
        }
        if (n < 45)
            continue;
        double slope = (sxy - sx * sy / n) / (sxx - sx * sx / n);
        if (fabs(slope) < 1.75 || fabs(slope) > 5)
            continue;
        double residual = syy - sy * sy / n - slope * (sxy - sx * sy / n);
        if (residual < n * 12 * 12)
            return 1;
    }
    return 0;
}
static inline int confirm_pattern(Confirmation *c, const Safety *s, SafetyResult r) {
    unsigned t = (s->track_pos + 127) & 127, b = (s->alarm_pos + 767) % 768;
    unsigned pair = 0, tone = 0;
    for (int i = 0; i < 12 && !pair; i++) {
        const SirenTrack *tr = s->tracks + i;
        double f = tr->frequency[t];
        if (tr->quality[t] > 4 && tr->age >= 4 && f > 510 && f < 1660)
            pair = harmonic(s, f, 4);
    }
    if (s->alarm_gate[b] && s->last_alarm_ratio > 2)
        tone = harmonic(s, s->alarm_bin[b], 2);
    unsigned p = c->pos;
    c->siren_total += pair;
    c->siren_total -= c->siren[p];
    c->siren[p] = pair;
    c->beep_total += tone;
    c->beep_total -= c->beep[p];
    c->beep[p] = tone;
    c->narrow_total -= c->narrow[p];
    c->narrow[p] = s->alarm_gate[b] && s->last_alarm_ratio > 12;
    c->narrow_total += c->narrow[p];
    c->pos = (p + 1) & 127;
    ToneTracker *tr = &c->tracker;
    int at = (tr->pos + 255) & 255, hz = tr->cues[at];
    tr->pairs[at] = hz && harmonic(s, hz, 1.5) ? hz : 0;
    int cadence = low_cadence(c, s);
    int sweep = early_sweep(s) || alternating(&c->tracker) || rising_line(s);
    if (short_alarm(&c->tracker))
        cadence = SAFETY_CO_T4;
    int accept = r.class_id == SAFETY_SIREN
                     ? c->siren_total >= 76 || smooth_sweep(s)
                     : r.class_id == SAFETY_HORN || c->beep_total >= 20 ||
                           (c->narrow_total >= 35 || (c->narrow_total >= 20 && !s->provisional &&
                                                      s->confirmed_class == r.class_id));
    /* A temporal-four device leaves a long gap after its fourth pulse.
     * Remember its measured pitch without holding the bypass open. When
     * the next group arrives, a matching tone can restore the room on
     * the first pulse. Require fresh evidence even at the expected time. */
    if (c->next_co_hz && ++c->co_age > 1030)
        c->next_co_hz = 0;
    if (c->next_co_hz && c->co_age > 735) {
        int repeat = s->alarm_gate[b] && fabs(s->alarm_bin[b] - c->next_co_hz) < 72 &&
                     s->last_alarm_ratio > 1.25 && (c->beep_run || c->strong_run || hz);
        if (repeat || tone_count(tr->candidates, tr->pos, 0, 6, c->next_co_hz, 20) >= 3)
            c->tone_hold = 334;
    }
    if (cadence) {
        c->active = (SafetyClass)cadence;
        c->hold = 334;
    } else if (sweep && (!c->active || c->active == SAFETY_SIREN)) {
        c->active = SAFETY_SIREN;
        c->hold = 334;
    } else if (r.active && r.hold_blocks == 334 && accept) {
        c->active = r.class_id;
        c->hold = 334;
    } else if (c->hold && !--c->hold)
        c->active = SAFETY_NONE;
    if (c->active == SAFETY_CO_T4 && c->hold == 334) {
        /* A median resists unrelated tones in the quiet intervals. */
        int hist[42] = {0}, n = 0;
        for (int i = 0; i < 125; i++) {
            int note = tr->candidates[(at - i) & 255];
            if (note) {
                hist[(note - 2900) / 10]++;
                n++;
            }
        }
        if (n >= 12) {
            for (int i = 0, count = 0; i < 42; i++) {
                count += hist[i];
                if (2 * count >= n) {
                    c->next_co_hz = 2905 + i * 10;
                    c->co_age = 0;
                    break;
                }
            }
        }
    }
    /* A coherent high-pitched pulse can finish before a T3 or T4
     * pattern is distinguishable. Restore the room immediately, but
     * report it as an unclassified tone until the pattern is known. */
    if (fabs(s->alarm_bin[b] - c->last_tone) > 65)
        c->beep_run = c->strong_run = 0;
    c->last_tone = s->alarm_bin[b];
    c->beep_run = tone ? (c->beep_run < 16 ? c->beep_run + 1 : 16) : 0;
    c->strong_run = c->narrow[p] ? (c->strong_run < 16 ? c->strong_run + 1 : 16) : 0;
    int early = tr->quick_hz && abs(tr->previous_hz - tr->quick_hz) < 10 && s->alarm_gate[b] &&
                s->last_alarm_ratio > 2.5;
    if (early || c->beep_run >= 7 || c->strong_run >= 7 || coherent_beep(&c->tracker))
        c->tone_hold = 334;
    else if (c->tone_hold)
        --c->tone_hold;
    return c->active ? (int)c->active : c->tone_hold ? 5 : 0;
}
#endif
