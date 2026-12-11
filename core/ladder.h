#ifndef EARSHOT_LADDER_H
#define EARSHOT_LADDER_H
#include "common.h"
typedef enum { RAW = 0, AI_SMALL = 1, AI_BIG = 2 } LadderStep;
typedef struct {
    const float *audio;
    uint64_t sequence, done_ns;
    int ready;
} AIResult;
typedef struct {
    float raw[ES_SAMPLES], ai[ES_FRAMES], ai_weight[ES_FRAMES], bypass[ES_SAMPLES];
    LadderStep step;
    int switched;
} LadderBlock;
typedef struct {
    float delay[64 * 2], last[3];
    unsigned pos;
    LadderStep step;
    int danger;
    uint64_t switches, rejected;
} Ladder;
void ladder_init(Ladder *s);
/* Results must match this sequence and complete <= deadline. Caller owns stable
 * immutable buffers until return and restores source-timestamp AGC gain first. */
void ladder_process(Ladder *s, const float raw[ES_SAMPLES], const AIResult *big,
                    const AIResult *small, uint64_t sequence, uint64_t deadline_ns,
                    LadderBlock *out);
/* Safety mix: full aligned raw + -12 dB AI class mix; one block equal-power
 * entry/exit. ai_mix excludes RAW bypass. Limiter remains authoritative. */
void ladder_danger(Ladder *s, int active, const LadderBlock *b, const float ai_mix[ES_SAMPLES],
                   const float normal[ES_SAMPLES], float out[ES_SAMPLES]);
#endif
