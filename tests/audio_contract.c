#include "../core/adapter.h"
#include "../core/fit.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
/* Exercise the same adapter object built on target, including its extra calls. */
void pipeline_correction(const float *);
void pipeline_personal(const double *);

int main(void) {
    double left[6],right[6],hz[]={250,500,1000,2000,4000,6000};
    for(int i=0;i<6;i++)if(scanf("%lf",&left[i])!=1)return 1;
    for(int i=0;i<6;i++)if(scanf("%lf",&right[i])!=1)return 1;
    Fit f;
    assert(!fit_init(&f,left,right));
    for(int e=0;e<2;e++)for(int i=0;i<6;i++)printf("%.10f ",fit_response_db(&f,e,hz[i]));
    pipeline_cfg cfg={12,12,-6,"personal"};
    float in[192],ai[96],correction[96],out[192];
    pipeline_stats st;
    unsigned seed=27;
    pipeline_init(&cfg);
    pipeline_personal(&f.taps[0][0]);
    double max_peak=0;
    for(int n=0;n<10000;n++){
        for(int i=0;i<96;i++){
            seed=1664525u*seed+1013904223u;
            float v=seed/2147483648.0-1;
            in[2*i]=in[2*i+1]=v*.1f;
            ai[i]=v*(n%2?100:1);
            correction[i]=-v*(n%3?10:100);
        }
        pipeline_correction(correction);
        pipeline_process(in,ai,2,n%12==3?1:0,out,&st);
        for(int i=0;i<192;i++){
            assert(isfinite(out[i])&&fabs(out[i])<=es_gain(-6));
            max_peak=fmax(max_peak,fabs(out[i]));
        }
    }
    /* No direct effect from the selected-speaker channel may survive RAW. */
    float bad[96]={0};bad[4]=NAN;
    pipeline_process(in,bad,2,0,out,&st);
    assert(st.ladder_step==0);
    pipeline_correction(bad);
    pipeline_process(in,ai,2,0,out,&st);
    assert(st.ladder_step==0);
    for(int i=0;i<192;i++)assert(isfinite(out[i]));
    pipeline_process(in,ai,2,0,out,&st);
    assert(st.ladder_step==2);
    printf("%.10f\n",max_peak);
    return 0;
}
