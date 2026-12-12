#ifndef EARSHOT_SPEAKER_H
#define EARSHOT_SPEAKER_H
enum { VOICE_SIZE = 256 };
int speaker_start(const char *path);
void speaker_close(void);
int representation(const float *signal, int n, float out[VOICE_SIZE]);
float similarity(const float a[VOICE_SIZE], const float b[VOICE_SIZE]);
#endif
