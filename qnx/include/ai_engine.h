#ifndef EARSHOT_AI_ENGINE_H
#define EARSHOT_AI_ENGINE_H
/* 16 kHz. 96 interleaved stereo input frames AFTER causal AGC.
 * Stateful mono output has a 64-sample source-timestamp delay.
 * Return 0 on success; nonzero output is never eligible for playback.
 * Reset only between streams/restarts, never per block. */
int ai_init(const char *model_dir);
void ai_reset(void);
int ai_step(const float in_stereo_interleaved[192], float out_mono[96]);
#endif
