#define _POSIX_C_SOURCE 200809L
#include "earshot.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
static void*readall(const char*p,size_t*n){FILE*f=fopen(p,"rb");if(!f){perror(p);return NULL;}if(fseek(f,0,SEEK_END)){fclose(f);return NULL;}long l=ftell(f);if(l<0){fclose(f);return NULL;}*n=(size_t)l;rewind(f);void*b=malloc(*n?*n:1);if(!b||fread(b,1,*n,f)!=*n){free(b);fclose(f);return NULL;}fclose(f);return b;}
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec*1e-6;}
static int cmp(const void*a,const void*b){double d=*(const double*)a-*(const double*)b;return(d>0)-(d<0);}
static float diff(const float*a,const float*b,size_t n){float v=0;for(size_t i=0;i<n;i++){float x=fabsf(a[i]-b[i]);if(!isfinite(x))return INFINITY;if(x>v)v=x;}return v;}
static void*rf(const char*dir,const char*name,size_t*n){char p[4096];snprintf(p,sizeof(p),"%s/%s",dir,name);return readall(p,n);}
int main(int argc,char**argv){
 if(argc<4 || (strcmp(argv[1],"validate")&&strcmp(argv[1],"bench"))){fprintf(stderr,"usage: %s validate WEIGHTS REFERENCE_DIR\n       %s bench WEIGHTS NETWORK_INPUT.f32 [blocks=10000] [warmup=200]\n",argv[0],argv[0]);return 2;}
 size_t nb;void*blob=readall(argv[2],&nb);void*mem=calloc(1,ear_model_bytes());if(!blob||!mem)return 2;
 int rc=ear_init(mem,ear_model_bytes(),blob,nb);if(rc){fprintf(stderr,"ear_init: %d\n",rc);return 2;}EarModel*m=mem;
 size_t ns=ear_state_floats(m);float*state=calloc(ns,4);void*work=malloc(ear_workspace_bytes(m));if(!state||!work)return 2;float out[96];
 if(!strcmp(argv[1],"validate")){
  size_t nx,ny,ni,nf;float*x=rf(argv[3],"network_input.f32",&nx),*y=rf(argv[3],"neural_output.f32",&ny),*initial=rf(argv[3],"initial_state.f32",&ni),*final=rf(argv[3],"final_state.f32",&nf);
  if(!x||!y||!initial||!final||ni!=ns*4||nf!=ns*4||nx%768||ny!=nx/2){fprintf(stderr,"reference size mismatch\n");return 2;}
  memcpy(state,initial,ni);size_t blocks=nx/768;float mx=0;double sq=0;
  for(size_t j=0;j<blocks;j++){ear_step(m,x+j*192,state,out,state,work);float d=diff(out,y+j*96,96);if(d>mx)mx=d;for(int k=0;k<96;k++){double v=out[k]-y[j*96+k];sq+=v*v;}}
  float sd=diff(state,final,ns);printf("{\"blocks\":%zu,\"audio_maxabs\":%.9g,\"audio_rmse\":%.9g,\"final_state_maxabs\":%.9g,\"threshold\":0.0001,\"pass\":%s}\n",blocks,mx,sqrt(sq/(blocks*96)),sd,mx<=1e-4f&&sd<=1e-4f?"true":"false");
  free(x);free(y);free(initial);free(final);rc=(mx<=1e-4f&&sd<=1e-4f)?0:1;
 }else{
  size_t nx;float*x=readall(argv[3],&nx);if(!x||!nx||nx%768)return 2;size_t count=argc>4?strtoul(argv[4],0,10):10000,warm=argc>5?strtoul(argv[5],0,10):200,frames=nx/768;if(!count)return 2;
  double*timings=malloc(count*sizeof(double));if(!timings)return 2;
  for(size_t j=0;j<warm;j++)ear_step(m,x+(j%frames)*192,state,out,state,work);
  volatile float sink=0;for(size_t j=0;j<count;j++){double t=now();ear_step(m,x+((j+warm)%frames)*192,state,out,state,work);timings[j]=now()-t;sink+=out[0];}
  double sum=0;for(size_t j=0;j<count;j++)sum+=timings[j];qsort(timings,count,sizeof(double),cmp);size_t p99=(size_t)ceil(count*.99)-1;
  printf("{\"blocks\":%zu,\"warmup\":%zu,\"threads\":1,\"p50_ms\":%.6f,\"p99_ms\":%.6f,\"max_ms\":%.6f,\"mean_ms\":%.6f,\"p99_target_ms\":3,\"target_pass\":%s,\"checksum\":%.9g,\"state_bytes\":%zu,\"workspace_bytes\":%zu,\"model_bytes\":%zu}\n",count,warm,timings[count/2],timings[p99],timings[count-1],sum/count,timings[p99]<=3?"true":"false",(double)sink,ns*4,ear_workspace_bytes(m),ear_model_bytes());free(x);free(timings);rc=0;
 }
 free(state);free(work);free(mem);free(blob);return rc;
}
