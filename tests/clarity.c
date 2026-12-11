#include "../core/fit.h"
#include <string.h>
void fitted(const double *hl, const float *input, int blocks, float *output, double *taps){
    Fit state;
    fit_init(&state,hl,hl+6);
    for(int ear=0;ear<2;ear++)
        fit_reference_design(hl+6*ear,state.taps[ear]);
    memcpy(taps,state.taps,sizeof(state.taps));
    state.reference=1;
    state.bypass=0;
    for(int i=0;i<blocks;i++)
        fit_process(&state,input+192*i,output+192*i);
}
