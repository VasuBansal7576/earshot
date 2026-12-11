#include "ladder.h"
#include <string.h>
void ladder_init(Ladder *s) {
    memset(s, 0, sizeof(*s));
}
static int valid(const AIResult *a, uint64_t seq, uint64_t deadline) {
    if (!a || !a->audio || !a->ready || a->sequence != seq || a->done_ns > deadline)
        return 0;
    int good = 1;
    for (int i = 0; i < ES_FRAMES; i++)
        good &= isfinite(a->audio[i]);
    return good;
}
void ladder_process(Ladder *s, const float *raw, const AIResult *big, const AIResult *small,
                    uint64_t seq, uint64_t deadline, LadderBlock *b) {
    int good[3] = {1, valid(small, seq, deadline), valid(big, seq, deadline)};
    const float *track[3] = {NULL, good[1] ? small->audio : NULL, good[2] ? big->audio : NULL};
    LadderStep next = good[2] ? AI_BIG : (good[1] ? AI_SMALL : RAW), old = s->step;
    b->step = next;
    b->switched = old != next;
    if (b->switched)
        s->switches++;
    if (big && big->ready && !good[2])
        s->rejected++;
    if (small && small->ready && !good[1])
        s->rejected++;
    for (int i = 0; i < ES_FRAMES; i++) {
        for (int e = 0; e < 2; e++) {
            b->raw[2 * i + e] = s->delay[2 * s->pos + e];
            s->delay[2 * s->pos + e] = raw[2 * i + e];
        }
        s->pos = (s->pos + 1) % 64;
        double t = (double)i / (ES_FRAMES - 1), a = b->switched ? cos(.5 * ES_PI * t) : 0,
               c = b->switched ? sin(.5 * ES_PI * t) : 1;
        double ai = 0, weight = 0, bypass = 0;
        if (b->switched) {
            if (old == RAW)
                bypass += a;
            else {
                ai += a * (good[old] ? track[old][i] : s->last[old]);
                weight += a;
            }
        }
        if (next == RAW)
            bypass += c;
        else {
            ai += c * track[next][i];
            weight += c;
        }
        b->ai[i] = (float)ai;
        b->ai_weight[i] = (float)weight;
        for (int e = 0; e < 2; e++)
            b->bypass[2 * i + e] = (float)(bypass * b->raw[2 * i + e]);
    }
    for (int k = 1; k < 3; k++)
        if (good[k])
            s->last[k] = track[k][ES_FRAMES - 1];
    s->step = next;
}
void ladder_danger(Ladder *s, int active, const LadderBlock *b, const float *ai,
                   const float *normal, float *out) {
    for (int i = 0; i < ES_FRAMES; i++) {
        double t = (double)i / (ES_FRAMES - 1), a = active ? 0 : 1, c = active ? 1 : 0;
        if (!!active != s->danger) {
            a = cos(.5 * ES_PI * t);
            c = sin(.5 * ES_PI * t);
            if (!active) {
                double z = a;
                a = c;
                c = z;
            }
        }
        for (int e = 0; e < 2; e++) {
            int j = 2 * i + e;
            out[j] = (float)(a * normal[j] + c * (b->raw[j] + es_gain(-12) * ai[j]));
        }
    }
    s->danger = !!active;
}
