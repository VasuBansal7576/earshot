/* A memory-only browser adapter for the same DSP translation units as QNX.
 * No guest scheduling, microphone, model, WASI file or network APIs here.
 * One worker owns one instance. Pads the gain ramp before the first sample. */
#include "../core/adapter.h"
#include <string.h>

#ifdef __wasm__
#define PUBLIC(name) __attribute__((export_name(#name)))
#else
#define PUBLIC(name)
#endif

void safety_horn(int enabled);
void pipeline_correction(const float *extra);
static float room[192], voice[96], extra[96], result[192];
static pipeline_stats current;

PUBLIC(input_ptr) float *input_ptr(void) { return room; }
PUBLIC(output_ptr) float *output_ptr(void) { return result; }
PUBLIC(speech_ptr) float *speech_ptr(void) { return voice; }
PUBLIC(extra_ptr) float *extra_ptr(void) { return extra; }
PUBLIC(reduction) float reduction(void) { return current.gain_reduction_db; }

PUBLIC(reset_engine)
void reset_engine(int profile, float speech_db, float rest_db, int horn) {
    static const char *names[] = {"normal", "mild", "moderate", "sloping"};
    pipeline_cfg cfg = {.speech_db=speech_db <= -60 ? -120 : speech_db,
                        .rest_db=rest_db <= -60 ? -120 : rest_db, .ceiling_dbfs=-6};
    strcpy(cfg.fit_profile, names[profile >= 0 && profile < 4 ? profile : 0]);
    memset(room, 0, sizeof(room));
    memset(voice, 0, sizeof(voice));
    memset(extra, 0, sizeof(extra));
    safety_init();
    safety_horn(horn);
    pipeline_init(&cfg);
    pipeline_correction(NULL);
    for (int i = 0; i < 260; ++i)
        pipeline_process(room, voice, 2, 0, result, &current);
}

PUBLIC(process_block)
int process_block(int source, int corrections) {
    int cls = safety_process(room);
    pipeline_correction(corrections ? extra : NULL);
    pipeline_process(room, source ? voice : NULL, source, cls, result, &current);
    return cls;
}
