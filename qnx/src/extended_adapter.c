/* Extend the frozen host reference in this translation unit only. Keep
 * its private, single-thread-owned engine state scoped to each process. */
#include "../../core/adapter.c"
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
    for(int p=1;p<4;p++)
        for(int ear=0;ear<2;ear++)
            fit_reference_design(audiograms[p][ear],reference_taps[p][ear]);
}
void select_reference(const char *name) {
    Fit *f=&output_engine.fit;
    int p=!strcmp(name,"ref_mild")?1:!strcmp(name,"ref_moderate")?2:!strcmp(name,"ref_sloping")?3:0;
    if(f->reference!=p){
        memset(f->ref_state,0,sizeof(f->ref_state));
        memset(f->ref_db,0,sizeof(f->ref_db));
    }
    f->reference=p;
    if(p){
        memcpy(f->taps,reference_taps[p],sizeof(f->taps));
        memcpy(f->gains_db,profiles[p].gains_db,sizeof(f->gains_db));
        f->bypass=0;
    }
}
