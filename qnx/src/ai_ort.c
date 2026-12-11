#include "ai_engine.h"
#include <dlfcn.h>
#include <stdio.h>
/* The model team owns the engine and dependency closure. This adapter only loads
 * the same 3-symbol ABI; AGC and timing stay in the process wrapper. */
static int (*engine_init)(const char *);
static void (*engine_reset)(void);
static int (*engine_step)(const float *,float *);
int ai_init(const char *dir){
 void *h=dlopen("/data/earshot/lib/libai_engine_ort.so",RTLD_NOW|RTLD_LOCAL);
 if(!h){fprintf(stderr,"dlopen AI: %s\n",dlerror());return -1;}
 engine_init=(int (*)(const char *))dlsym(h,"ai_init");
 engine_reset=(void (*)(void))dlsym(h,"ai_reset");
 engine_step=(int (*)(const float *,float *))dlsym(h,"ai_step");
 if(!engine_init||!engine_reset||!engine_step)return -1;
 return engine_init(dir);
}
void ai_reset(void){if(engine_reset)engine_reset();}
int ai_step(const float in[192],float out[96]){return engine_step?engine_step(in,out):-1;}
