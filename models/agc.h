#ifndef EARSHOT_MODEL_AGC_H
#define EARSHOT_MODEL_AGC_H
#include <math.h>
/* Sample buffers are interleaved stereo float32. No lookahead or allocation. */
typedef struct {double target, power, gain_db, a, b;} EarshotAGC;
static double earshot_clip(double x,double lo,double hi){return fmax(lo,fmin(hi,x));}
static void earshot_agc_init(EarshotAGC *s,double target_rms){
 s->target=target_rms;s->power=.1*.1;
 s->gain_db=earshot_clip(20*log10(target_rms/.1),-60,40);
 s->a=exp(-96.0/(16000*.5));s->b=s->a;
}
static double earshot_agc_process(EarshotAGC *s,const float *in,float *out){
 double desired=earshot_clip(20*log10(s->target/sqrt(fmax(s->power,1e-12))),-60,40);
 s->gain_db+=earshot_clip((1-s->b)*(desired-s->gain_db),-12*.006,12*.006);
 double gain=pow(10,s->gain_db/20),energy=0;
 for(int i=0;i<192;i++){double x=in[i];out[i]=(float)(x*gain);energy+=x*x;}
 s->power=s->a*s->power+(1-s->a)*energy/192;return gain;
}
#endif
