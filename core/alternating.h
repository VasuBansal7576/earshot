#ifndef EARSHOT_ALTERNATING_H
#define EARSHOT_ALTERNATING_H

#include "safety.h"
#include <stdlib.h>

/* Accumulate the four lower complex bands across 16 hops. A passing
 * two-tone siren is often underneath speech. The longer transform can
 * resolve a pair of narrow lines without requiring either to dominate
 * the room. Only the last 1.536 seconds of peak positions are retained. */
typedef struct {
    double wave[16][2], energy[16];
    double slot[16][4][2][2];
    uint64_t lines[64];
    unsigned pos, age;
} NoteHistory;

static inline void notes_init(NoteHistory *s) {
    *s = (NoteHistory){0};
    for (int i = 0; i < 16; i++) {
        s->wave[i][0] = cos(i * 2 * ES_PI / 16);
        s->wave[i][1] = -sin(i * 2 * ES_PI / 16);
    }
}
static inline uint64_t ridges(const NoteHistory *s) {
    double total = 1e-14, power[55];
    for (int i = 0; i < 16; i++)
        total += s->energy[i];
    if (total < 1e-7)
        return 0;
    /* 52..106 bins at 10.4167 Hz. Each band is demodulated relative
     * to its nearest 6 ms bin, using a 16-point phase table. */
    for (int k = 52; k <= 106; k++) {
        int band = (k + 8) / 16 - 4;
        if (band < 0)
            band = 0;
        double re[2] = {0}, im[2] = {0};
        for (int i = 0; i < 16; i++) {
            const double *w = s->wave[(k * i) & 15];
            for (int e = 0; e < 2; e++) {
                const double *z = s->slot[i][band][e];
                re[e] += z[0] * w[0] - z[1] * w[1];
                im[e] += z[0] * w[1] + z[1] * w[0];
            }
        }
        power[k - 52] = re[0] * re[0] + im[0] * im[0] + re[1] * re[1] + im[1] * im[1];
    }
    uint64_t peaks = 0;
    for (int i = 3; i < 52; i++) {
        double skirt = power[i - 3] + power[i - 2] + power[i + 2] + power[i + 3];
        if (power[i] > total * .85 && power[i] > power[i - 1] && power[i] >= power[i + 1] &&
            power[i] > skirt * 1.3)
            peaks |= UINT64_C(1) << i;
    }
    return peaks;
}
static inline int sustained(const NoteHistory *s, int lag, int note, int half) {
    uint64_t mask = ((UINT64_C(1) << (half * 2 + 1)) - 1) << (note - half);
    int n = 0;
    for (int j = 0; j < 9; j++)
        n += !!(s->lines[(s->pos + 63 - lag - j) & 63] & mask);
    return n;
}
static inline int two_tone(NoteHistory *s) {
    /* Test A-B-A-B over 4 x 216 ms windows. Reject notes that stay
     * present under each other, and tolerate approaching/retreating pitch. */
    if (s->age < 44)
        return 0;
    uint64_t current = s->lines[(s->pos + 63) & 63];
    while (current) {
        int i = __builtin_ctzll(current);
        current &= current - 1;
        if (sustained(s, 0, i, 1) < 6)
            continue;
        for (int stride = 12; stride <= 18; stride++) {
            if (sustained(s, stride, i, 1) > 1 || sustained(s, 2 * stride, i, 1) < 6)
                continue;
            uint64_t other = s->lines[(s->pos + 59 - stride) & 63];
            while (other) {
                int j = __builtin_ctzll(other);
                other &= other - 1;
                int low = i < j ? i : j, high = i < j ? j : i;
                if (abs(3 * (high + 52) - 4 * (low + 52)) > 6 || high - low < 15)
                    continue;
                if (sustained(s, stride, j, 1) >= 6 && sustained(s, 0, j, 1) <= 1 &&
                    sustained(s, 2 * stride, j, 1) <= 1 && sustained(s, 3 * stride, j, 1) >= 6 &&
                    sustained(s, 3 * stride, i, 1) <= 1)
                    return 1;
            }
        }
    }
    return 0;
}
#endif
