/* Four independent recurrent banks share a read-only, single-thread ORT session.
 * A bank predicts five sorted labels. Select only banks with non-neutral gains.
 * Semaphore waits belong exclusively to the untrusted, disposable AI worker.
 * Neither the safety lane nor the output process ever waits for these jobs. */
#include <onnxruntime_c_api.h>
#include <pthread.h>
#include <semaphore.h>
#include <errno.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "shapes.h"
#ifdef EARSHOT_LIVE
#define BANK_MODEL "mlp5-last.onnx"
#define bank_specs mlp5_spec
#define bank_outputs mlp5_outputs
#else
#define BANK_MODEL "big5-last.onnx"
#define bank_specs big5_spec
#define bank_outputs big5_outputs
#endif

enum { BANKS=4, SLOTS=5, BLOCK=96 };
static const int preferred[BANKS][SLOTS]={
    {2,3,13,16,17}, {0,1,4,8,9}, {5,6,10,11,12}, {7,14,15,18,19}
};
typedef struct {
    OrtValue *inputs[2][18], *outputs[2][17];
    float *states[2], mask[20], result[SLOTS*BLOCK];
    int phase,rc,active;
    sem_t go,done;
    pthread_t thread;
} Bank;
static Bank banks[BANKS];
static int classes[BANKS][SLOTS];
static const OrtApi *ort;
static OrtSession *session;
static OrtMemoryInfo *mem;
static OrtEnv *env;
static const char *names[18];
static size_t state_count;
static float audio[BLOCK*2];
static int started;

static int check(OrtStatus *e){
    if(!e)return 0;
    fprintf(stderr,"track engine: %s\n",ort->GetErrorMessage(e));
    ort->ReleaseStatus(e);
    return -1;
}
#define CHECK(cmd) do { if(check(cmd))return -1; }while(0)
static int bind_tensor(float *p,const TensorSpec *spec,OrtValue **v){
    return check(ort->CreateTensorWithDataAsOrtValue(mem,p,spec->count*sizeof(float),
        spec->shape,spec->rank,ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,v));
}
static void run(Bank *b){
    int phase=b->phase;
    b->rc=check(ort->Run(session,NULL,names,(const OrtValue*const*)b->inputs[phase],
                        18,bank_outputs,17,b->outputs[phase]));
    b->phase=1-phase;
}
static int take(sem_t *s){
    int rc;do {rc=sem_wait(s);}while(rc<0&&errno==EINTR);
    return rc;
}
static void *worker(void *p){
    Bank *b=p;
    while(take(&b->go)==0){run(b);sem_post(&b->done);}
    return NULL;
}
static void clear(Bank *b){
    for(int p=0;p<2;p++)memset(b->states[p],0,state_count*sizeof(float));
    b->phase=0;
}
void tracks_reset(void){
    for(int i=0;i<BANKS;i++){clear(&banks[i]);banks[i].active=0;}
}
int tracks_init(const char *dir){
    ort=OrtGetApiBase()->GetApi(ORT_API_VERSION);
    if(!ort||!dir)return -1;
    OrtSessionOptions *opts;
    CHECK(ort->CreateEnv(ORT_LOGGING_LEVEL_WARNING,"stems",&env));
    CHECK(ort->CreateSessionOptions(&opts));
    CHECK(ort->SetIntraOpNumThreads(opts,1));
    CHECK(ort->SetInterOpNumThreads(opts,1));
    CHECK(ort->SetSessionExecutionMode(opts,ORT_SEQUENTIAL));
    CHECK(ort->SetSessionGraphOptimizationLevel(opts,ORT_ENABLE_ALL));
    char path[4096];snprintf(path,sizeof(path),"%s/" BANK_MODEL,dir);
    CHECK(ort->CreateSession(env,path,opts,&session));
    ort->ReleaseSessionOptions(opts);
    CHECK(ort->CreateCpuMemoryInfo(OrtArenaAllocator,OrtMemTypeDefault,&mem));
    for(int i=0;i<18;i++){
        names[i]=bank_specs[i].name;
        if(i>=2)state_count+=bank_specs[i].count;
    }
    const TensorSpec shape={"output",3,{1,SLOTS,BLOCK,0},SLOTS*BLOCK};
    memcpy(classes,preferred,sizeof(classes));
    for(int i=0;i<BANKS;i++){
        Bank *b=banks+i;
        for(int j=0;j<SLOTS;j++)b->mask[classes[i][j]]=1;
        if(sem_init(&b->go,0,0)||sem_init(&b->done,0,0))return -1;
        for(int p=0;p<2;p++)if(!(b->states[p]=calloc(state_count,sizeof(float))))return -1;
        for(int p=0;p<2;p++){
            if(bind_tensor(audio,&bank_specs[0],&b->inputs[p][0])||
               bind_tensor(b->mask,&bank_specs[1],&b->inputs[p][1])||
               bind_tensor(b->result,&shape,&b->outputs[p][0]))return -1;
            size_t off=0;
            for(int j=2;j<18;j++){
                const TensorSpec *s=bank_specs+j;
                if(bind_tensor(b->states[p]+off,s,&b->inputs[p][j])||
                   bind_tensor(b->states[1-p]+off,s,&b->outputs[p][j-1]))return -1;
                off+=s->count;
            }
        }
    }
    return 0;
}
/* Keep the default group stable. Pack changed labels before neutral ones,
 * always keeping speech in the first group. A changed mask invalidates only
 * that bank's recurrent history. The studio asks for all labels, preserving
 * the four published groups exactly. */
static void select_groups(unsigned mask){
    unsigned needed=mask|(1u<<17);
    int order[20]={17},n=1;
    for(int pass=1;pass>=0;pass--)
        for(int i=0;i<BANKS;i++)for(int j=0;j<SLOTS;j++){
            int label=preferred[i][j];
            if(label!=17&&!!(needed&(1u<<label))==pass)order[n++]=label;
        }
    for(int i=0;i<BANKS;i++){
        int *g=order+i*SLOTS;
        for(int j=1;j<SLOTS;j++){
            int k=j,v=g[j];
            while(k>0&&g[k-1]>v){g[k]=g[k-1];k--;}
            g[k]=v;
        }
        if(memcmp(g,classes[i],sizeof(classes[i]))){
            Bank *b=banks+i;
            memcpy(classes[i],g,sizeof(classes[i]));
            memset(b->mask,0,sizeof(b->mask));
            for(int j=0;j<SLOTS;j++)b->mask[g[j]]=1;
            clear(b);
        }
    }
}
int tracks_step(const float *x,float *out,unsigned mask){
    select_groups(mask);
    if(!started){
        started=-1;
        for(int i=1;i<BANKS;i++)
            if(pthread_create(&banks[i].thread,NULL,worker,banks+i))return -1;
        started=1;
    }
    if(started<0)return -1;
    for(int j=0;j<BLOCK;j++){audio[j]=x[2*j];audio[BLOCK+j]=x[2*j+1];}
    memset(out,0,20*BLOCK*sizeof(*out));
    for(int i=1;i<BANKS;i++){
        Bank *b=banks+i;
        int active=0;
        for(int j=0;j<SLOTS;j++)active|=mask&(1u<<classes[i][j]);
        if(active&&!b->active)clear(b);
        b->active=active;
        if(active&&sem_post(&b->go))return -1;
    }
    run(banks);
    int rc=0;
    for(int i=0;i<BANKS;i++){
        Bank *b=banks+i;
        if(i&&!b->active)continue;
        if(i&&take(&b->done))return -1;
        rc|=b->rc;
        for(int j=0;j<SLOTS;j++)memcpy(out+classes[i][j]*BLOCK,b->result+j*BLOCK,BLOCK*sizeof(float));
    }
    return rc;
}
