#ifndef EARSHOT_RUNTIME_PIPELINE_H
#define EARSHOT_RUNTIME_PIPELINE_H
/* Runtime adapter ABI. Engine owns its state. No allocation, waits or OS calls
 * in process/configure. Real engine aligns raw with 64-sample-late AI internally.
 * Stub is explicitly raw stereo passthrough, with no 64-sample shift. */
typedef struct {
    float speech_db, rest_db, ceiling_dbfs;
    char fit_profile[16]; /* normal, mild, moderate, sloping */
} pipeline_cfg;
typedef struct {
    float input_rms, output_rms, peak, gain_reduction_db;
    int ladder_step, safety_class, clamped;
} pipeline_stats;
void pipeline_init(const pipeline_cfg *cfg);
void pipeline_configure(const pipeline_cfg *cfg);
void pipeline_new_stream(void);
#define ES_MONITOR_UNAVAILABLE 6
void pipeline_process(const float raw[192], const float *ai_mono_or_NULL,
                      int ai_src, int safety_class, float out[192],
                      pipeline_stats *st);
#endif
