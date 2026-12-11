#ifndef EARSHOT_SAFETY_H
#define EARSHOT_SAFETY_H
#include "common.h"
typedef enum {
    SAFETY_NONE = 0,
    SAFETY_SIREN = 1,
    SAFETY_SMOKE_T3 = 2,
    SAFETY_CO_T4 = 3,
    SAFETY_HORN = 4
} SafetyClass;
typedef struct {
    int active;
    SafetyClass class_id;
    unsigned hold_blocks;
} SafetyResult;
typedef struct {
    float frequency[128], quality[128];
    double last_frequency;
    unsigned age, missing;
} SirenTrack;
typedef struct {
    SirenTrack tracks[12];
    unsigned track_pos;
    unsigned char ridges[128][24];
    unsigned char ridge_before[24], ridge_middle[24], ridge_now[24];
    float history[2][256];
    double window[256], tw_re[128], tw_im[128];
    unsigned pos;
    double pitch[256];
    unsigned pitch_pos, blocks;
    int tonal[256];
    double alarm_gate[768], alarm_bin[768];
    unsigned alarm_pos;
    int horn_blocks, enable_horn;
    unsigned hold;
    int provisional;
    SafetyClass confirmed_class;
    SafetyClass class_id;
    uint64_t faults;
    /* Diagnostic fields for repeatable evaluation. */
    double last_pitch, last_tonality, last_alarm_ratio;
} Safety;
void safety_state_init(Safety *s, int enable_horn);
SafetyResult safety_state_process(Safety *s, const float stereo96[ES_SAMPLES]);
#endif
