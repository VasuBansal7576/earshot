#define _POSIX_C_SOURCE 200809L
#include <onnxruntime_c_api.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <stdint.h>
#include "ai_engine.h"
#include "shapes.h"
static const OrtApi *api;
static OrtEnv *env;
static OrtSession *session;
static OrtSessionOptions *opts;
static OrtMemoryInfo *mem;
static OrtValue *input_values[2][18], *output_values[2][17];
static float *states[2], audio[192], embedding[20], output[96];
static const TensorSpec *spec;
static const char **out_names;
static const char *in_names[18];
static size_t state_count;
static int bank;
static int check(OrtStatus *s) { if(!s)return 0; fprintf(stderr,"ORT: %s\n",api->GetErrorMessage(s)); api->ReleaseStatus(s); return -1; }
#define TRY(x) do { if(check(x)) return -1; } while(0)
static void close_engine(void) {
 if(!api)return;
 for(int b=0;b<2;b++) { for(int i=0;i<18;i++) if(input_values[b][i]) {api->ReleaseValue(input_values[b][i]);input_values[b][i]=NULL;} for(int i=0;i<17;i++) if(output_values[b][i]) {api->ReleaseValue(output_values[b][i]);output_values[b][i]=NULL;} free(states[b]);states[b]=NULL; }
 if(session)api->ReleaseSession(session);
 if(opts)api->ReleaseSessionOptions(opts);
 if(mem)api->ReleaseMemoryInfo(mem);
 if(env)api->ReleaseEnv(env);
 session=NULL;opts=NULL;mem=NULL;env=NULL;
}
void ai_reset(void) { if(!session)return; memset(states[0],0,state_count*sizeof(float));memset(states[1],0,state_count*sizeof(float));memset(output,0,sizeof(output));bank=0; }
static int tensor(float *p, const TensorSpec *s, OrtValue **v) {return check(api->CreateTensorWithDataAsOrtValue(mem,p,s->count*sizeof(float),s->shape,s->rank,ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,v));}
static int engine_init(const char *path,int small,int threads) {
 close_engine();api=OrtGetApiBase()->GetApi(ORT_API_VERSION);if(!api){fprintf(stderr,"Unsupported ORT C API %d\n",ORT_API_VERSION);return -1;}
 spec=small?small_spec:big_spec;out_names=small?small_outputs:big_outputs;
 TRY(api->CreateEnv(ORT_LOGGING_LEVEL_WARNING,"earshot",&env));TRY(api->CreateSessionOptions(&opts));
 TRY(api->SetIntraOpNumThreads(opts,threads));TRY(api->SetInterOpNumThreads(opts,1));TRY(api->SetSessionExecutionMode(opts,ORT_SEQUENTIAL));TRY(api->SetSessionGraphOptimizationLevel(opts,ORT_ENABLE_ALL));
 TRY(api->CreateSession(env,path,opts,&session));TRY(api->CreateCpuMemoryInfo(OrtArenaAllocator,OrtMemTypeDefault,&mem));
 state_count=0;for(int i=0;i<18;i++){in_names[i]=spec[i].name;if(i>=2)state_count+=spec[i].count;}
 memset(embedding,0,sizeof(embedding));embedding[17]=1;
 for(int b=0;b<2;b++) {states[b]=calloc(state_count,sizeof(float));if(!states[b])return -1;}
 TensorSpec out_spec={"output",3,{1,1,96,0},96};
 for(int b=0;b<2;b++) {
  if(tensor(audio,&spec[0],&input_values[b][0])||tensor(embedding,&spec[1],&input_values[b][1])||tensor(output,&out_spec,&output_values[b][0]))return -1;
  size_t off=0;
  for(int i=2;i<18;i++) {if(tensor(states[b]+off,&spec[i],&input_values[b][i])||tensor(states[1-b]+off,&spec[i],&output_values[b][i-1]))return -1;off+=spec[i].count;}
 }
 ai_reset();return 0;
}
int ai_init(const char *model_dir) {
 char p[4096],line[128],model[16]="big";int threads=2;
 close_engine();
 if(!model_dir)return -1;
 snprintf(p,sizeof(p),"%s/ai_engine.conf",model_dir);FILE*f=fopen(p,"r");
 if(f){while(fgets(line,sizeof(line),f)){
  if(line[0]=='#'||line[0]=='\n')continue;
  if(!strncmp(line,"model=",6)){char trailing;if(sscanf(line+6,"%15s %c",model,&trailing)!=1){fclose(f);return -1;}}
  else if(!strncmp(line,"threads=",8)){char trailing;if(sscanf(line+8,"%d %c",&threads,&trailing)!=1){fclose(f);return -1;}}
  else {fprintf(stderr,"Invalid ai_engine.conf line\n");fclose(f);return -1;}
 }fclose(f);}
 if((strcmp(model,"big")&&strcmp(model,"small"))||(threads!=1&&threads!=2))return -1;
 snprintf(p,sizeof(p),"%s/%s-last.onnx",model_dir,model);
 int rc=engine_init(p,!strcmp(model,"small"),threads);if(rc)close_engine();return rc;
}
int ai_step(const float in[192],float out[96]) {
 if(!session||!in||!out)return -1;
 for(int i=0;i<96;i++){audio[i]=in[2*i];audio[96+i]=in[2*i+1];}
 if(check(api->Run(session,NULL,in_names,(const OrtValue*const*)input_values[bank],18,out_names,17,output_values[bank])))return -1;
 bank=1-bank;memcpy(out,output,sizeof(output));return 0;
}
#ifdef EARSHOT_ORT_CLI
static float *read_floats(const char *dir,const char *name,size_t count) {char p[4096];snprintf(p,sizeof(p),"%s/%s.f32",dir,name);FILE*f=fopen(p,"rb");if(!f){perror(p);exit(2);}float *v=malloc(count*sizeof(float));if(!v||fread(v,sizeof(float),count,f)!=count||fgetc(f)!=EOF){fprintf(stderr,"Invalid file size: %s\n",p);exit(2);}fclose(f);return v;}
static double maxerr(const float*a,const float*b,size_t n){double m=0;for(size_t i=0;i<n;i++){double e=fabs((double)a[i]-b[i]);if(!isfinite(e))return INFINITY;if(e>m)m=e;}return m;}
static uint64_t ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return(uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static int cmp(const void*a,const void*b){uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return(x>y)-(x<y);}
int main(int argc,char**argv) {
 if(argc<6){fprintf(stderr,"Usage: %s validate|bench MODEL.onnx big|small REFDIR THREADS [BLOCKS]\n",argv[0]);return 2;}
 int threads=atoi(argv[5]), small=!strcmp(argv[3],"small");if(engine_init(argv[2],small,threads))return 2;
 fprintf(stderr,"ORT runtime %s; API %d; model %s; threads %d; state %zu\n",OrtGetApiBase()->GetVersionString(),ORT_API_VERSION,argv[3],threads,state_count);
 float *input=read_floats(argv[4],"network_input",2000*192),interleaved[192],out[96];
 if(!strcmp(argv[1],"validate")) {
  float*initial=read_floats(argv[4],"initial_state",state_count),*final=read_floats(argv[4],"final_state",state_count),*ref=read_floats(argv[4],"neural_output",2000*96),*gain=read_floats(argv[4],"aligned_gain",2000*96),*restored=read_floats(argv[4],"output",2000*96);
  memcpy(states[bank],initial,state_count*4);double ae=0,re=0;
  for(int b=0;b<2000;b++){for(int i=0;i<96;i++){interleaved[2*i]=input[b*192+i];interleaved[2*i+1]=input[b*192+96+i];}if(ai_step(interleaved,out))return 2;double e=maxerr(out,ref+b*96,96);if(e>ae)ae=e;for(int i=0;i<96;i++){double z=fabs((double)(out[i]/gain[b*96+i])-restored[b*96+i]);if(z>re)re=z;}}
  double se=maxerr(states[bank],final,state_count);int pass=ae<=1e-4&&re<=1e-4&&se<=1e-4;
  printf("{\"model\":\"%s\",\"runtime\":\"%s\",\"threads\":%d,\"blocks\":2000,\"audio_max_abs\":%.12g,\"restored_max_abs\":%.12g,\"final_state_max_abs\":%.12g,\"pass\":%s}\n",argv[3],OrtGetApiBase()->GetVersionString(),threads,ae,re,se,pass?"true":"false");free(initial);free(final);free(ref);free(gain);free(restored);free(input);close_engine();return pass?0:1;
 }
 if(!strcmp(argv[1],"stream")) {
  if(argc<7)return 2;
  int n=argc>7?atoi(argv[7]):10000;FILE*f=fopen(argv[6],"wb");if(!f)return 2;
  for(int b=0;b<n;b++){int k=b%2000;for(int i=0;i<96;i++){interleaved[2*i]=input[k*192+i];interleaved[2*i+1]=input[k*192+96+i];}if(ai_step(interleaved,out))return 2;if(fwrite(out,4,96,f)!=96)return 2;}fclose(f);
  char path[4096];snprintf(path,sizeof(path),"%s.state",argv[6]);f=fopen(path,"wb");if(!f)return 2;if(fwrite(states[bank],4,state_count,f)!=state_count)return 2;fclose(f);
  printf("{\"model\":\"%s\",\"threads\":%d,\"blocks\":%d,\"state_floats\":%zu,\"reset_count\":1}\n",argv[3],threads,n,state_count);free(input);close_engine();return 0;
 }
 int n=argc>6?atoi(argv[6]):10000;if(n<100)return 2;uint64_t *times=malloc((size_t)n*8),max=0,total=0;int over3=0,over6=0;
 for(int b=-200;b<n;b++){int k=(b+200)%2000;for(int i=0;i<96;i++){interleaved[2*i]=input[k*192+i];interleaved[2*i+1]=input[k*192+96+i];}uint64_t t=ns();if(ai_step(interleaved,out))return 2;t=ns()-t;if(b>=0){times[b]=t;total+=t;if(t>max)max=t;if(t>3000000)over3++;if(t>6000000)over6++;}}
 qsort(times,n,8,cmp);printf("{\"model\":\"%s\",\"runtime\":\"%s\",\"threads\":%d,\"blocks\":%d,\"p50_ms\":%.9g,\"p99_ms\":%.9g,\"max_ms\":%.9g,\"mean_ms\":%.9g,\"over_3ms\":%d,\"over_6ms\":%d}\n",argv[3],OrtGetApiBase()->GetVersionString(),threads,n,times[n/2]/1e6,times[(n*99)/100]/1e6,max/1e6,(double)total/n/1e6,over3,over6);free(times);free(input);close_engine();return 0;
}
#endif
