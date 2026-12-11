#ifndef EARSHOT_AI_ENGINE_H
#define EARSHOT_AI_ENGINE_H
/* 16kHz, post-AGC interleaved stereo96 frames; mono output delayed64. */
int ai_init(const char *model_dir);
void ai_reset(void);
int ai_step(const float in_stereo_interleaved[192], float out_mono[96]);
#endif
