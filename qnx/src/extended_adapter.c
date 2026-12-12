/* Extend the frozen host reference in this translation unit only. Keep
 * its private, single-thread-owned engine state scoped to each process. */
#include "../../core/adapter.h"
#include "../../core/confirmation.h"
#define pipeline_process original_pipeline_process
#define safety_init original_safety_init
#define safety_process original_safety_process
#include "../../core/adapter.c"
#undef pipeline_process
void pipeline_process(const float raw[192], const float *ai, int source,
                      int cls, float out[192], pipeline_stats *st) {
  /* Code 5 is an unclassified tone. Code 6 is a missing safety result.
   * In the latter case restore stereo without any extra warning gain.
   * Neither is reported to the UI as a confirmed alarm. */
  output_engine.monitor_unavailable = cls == 6;
  original_pipeline_process(raw, ai, source, cls == 5 || cls == 6 ? 2 : cls,
                            out, st);
  if (st && (cls == 5 || cls == 6))
    st->safety_class = cls;
}
void pipeline_new_stream(void) { pipeline_clear_history(&output_engine); }
#undef safety_init
#undef safety_process
static Confirmation confirmation;
void safety_init(void) {
  original_safety_init();
  confirmation = (Confirmation){0};
  tone_init(&confirmation.tracker);
}
int safety_process(const float raw[192]) {
  tones(&confirmation.tracker, raw);
  SafetyResult r = safety_state_process(&safety_engine, raw);
  return confirm_pattern(&confirmation, &safety_engine, r);
}
void safety_horn(int enable) { safety_engine.enable_horn = !!enable; }
void pipeline_personal(const double *taps) {
  memcpy(output_engine.fit.taps, taps, sizeof(output_engine.fit.taps));
  output_engine.fit.bypass = 0;
}
void pipeline_correction(const float *correction) {
  output_engine.correction = correction;
}
static double reference_taps[4][2][FIT_TAPS];
void prepare_references(void) {
  for (int p = 1; p < 4; p++)
    for (int ear = 0; ear < 2; ear++)
      fit_reference_design(audiograms[p][ear], reference_taps[p][ear]);
}
void select_reference(const char *name) {
  Fit *f = &output_engine.fit;
  int p = !strcmp(name, "ref_mild")       ? 1
          : !strcmp(name, "ref_moderate") ? 2
          : !strcmp(name, "ref_sloping")  ? 3
                                          : 0;
  if (f->reference != p) {
    memset(f->ref_state, 0, sizeof(f->ref_state));
    memset(f->ref_db, 0, sizeof(f->ref_db));
  }
  f->reference = p;
  if (p) {
    memcpy(f->taps, reference_taps[p], sizeof(f->taps));
    memcpy(f->gains_db, profiles[p].gains_db, sizeof(f->gains_db));
    f->bypass = 0;
  }
}
