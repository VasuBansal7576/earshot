/* Single-session, file-only frontend for WeSpeaker. Not called by the audio clock. */
#ifndef EARSHOT_FOLLOW_FEATURES_H
#define EARSHOT_FOLLOW_FEATURES_H
enum {
    SAMPLE_RATE = 16000,
    LIMIT = 12 * SAMPLE_RATE,
    MEL = 80,
    FRAME = 400,
    HOP = 160,
    NFEATURES = 1 + (LIMIT - FRAME) / HOP
};
/* Returns the number of centered log-filterbank vectors, or zero for an unusable clip. */
int speech_features(const float *x, int n, float *out);
int normalize_level(float *x, int n);
#endif
