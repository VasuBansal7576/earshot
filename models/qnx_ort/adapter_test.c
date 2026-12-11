#define _POSIX_C_SOURCE 200809L
#include "ai_engine.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
static float *read32(const char *dir,const char *name,size_t n){char p[4096];snprintf(p,sizeof(p),"%s/%s.f32",dir,name);FILE*f=fopen(p,"rb");if(!f){perror(p);exit(2);}float*a=malloc(n*4);if(!a||fread(a,4,n,f)!=n){fclose(f);exit(2);}fclose(f);return a;}
int main(int argc,char**argv){
 if(argc!=3){fprintf(stderr,"Usage: %s MODELDIR REFDIR\n",argv[0]);return 2;}
 float*x=read32(argv[2],"network_input",2000*192),*ref=read32(argv[2],"neural_output",2000*96),in[192],out[96],first[100*96];
 if(ai_init(argv[1]))return 2;
 double error=0;
 for(int b=0;b<2000;b++){for(int i=0;i<96;i++){in[2*i]=x[b*192+i];in[2*i+1]=x[b*192+96+i];}if(ai_step(in,out))return 2;for(int i=0;i<96;i++){double e=fabs((double)out[i]-ref[b*96+i]);if(!isfinite(e))return 2;if(e>error)error=e;}if(b<100)memcpy(first+b*96,out,96*4);}
 ai_reset();int reset_equal=1;
 for(int b=0;b<100;b++){for(int i=0;i<96;i++){in[2*i]=x[b*192+i];in[2*i+1]=x[b*192+96+i];}if(ai_step(in,out))return 2;if(memcmp(out,first+b*96,96*4))reset_equal=0;}
 int invalid_init_rejected=ai_init("/tmp/models/ort/nonexistent-config-directory")!=0;
 int step_after_failed_init_rejected=ai_step(in,out)!=0;
 printf("{\"blocks\":2000,\"audio_max_abs\":%.12g,\"reset_first100_bit_equal\":%s,\"invalid_init_rejected\":%s,\"step_after_failed_init_rejected\":%s,\"pass\":%s}\n",error,reset_equal?"true":"false",invalid_init_rejected?"true":"false",step_after_failed_init_rejected?"true":"false",error<=1e-4&&reset_equal&&invalid_init_rejected&&step_after_failed_init_rejected?"true":"false");free(x);free(ref);return error<=1e-4&&reset_equal&&invalid_init_rejected&&step_after_failed_init_rejected?0:1;
}
