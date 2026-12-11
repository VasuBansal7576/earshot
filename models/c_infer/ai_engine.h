#ifndef EARSHOT_AI_ENGINE_H
#define EARSHOT_AI_ENGINE_H
/* Matches qnx/include/ai_engine.h. 16kHz, post-AGC interleaved stereo in;
 * mono96 out with 64 sample delay. Singleton, one calling thread. */
int ai_init(const char *model_dir);
void ai_reset(void);
int ai_step(const float in_stereo_interleaved[192], float out_mono[96]);
#endif
