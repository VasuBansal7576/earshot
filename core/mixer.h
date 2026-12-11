#ifndef EARSHOT_MIXER_H
#define EARSHOT_MIXER_H
#include "common.h"
typedef struct {
    double speech, rest, target_speech, target_rest, slew_db;
} Mixer;
void mixer_init(Mixer *s, double slew_db_per_block);
/* Linear targets [0, +12 dB]; zero means mute. dB slew per block with
 * a -120 dB floor for mute, interpolated in amplitude per sample. */
void mixer_set(Mixer *s, double speech, double rest);
void mixer_process(Mixer *s, const float raw[ES_SAMPLES], const float ai[ES_FRAMES],
                   float out[ES_SAMPLES]);
#endif
