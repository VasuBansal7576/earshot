#ifndef EARSHOT_FRONT_H
#define EARSHOT_FRONT_H
#include <stdint.h>

/* One instance per continuous 16 kHz stream. No allocation or system calls.
 * Estimate the centered component only. Leave protection and output to QNX. */
typedef struct {
    float history[2][128];
    float memory[2][65][4];
    float overlap[64];
    float input_energy, residual_energy, side_energy, strength;
    unsigned primed;
} Front;

void front_reset(Front *state);
int front_block(Front *state, const float stereo[192], float estimate[96]);
#endif
