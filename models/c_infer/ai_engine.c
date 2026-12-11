#include "ai_engine.h"
#include "earshot.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <errno.h>
#include <ctype.h>
/* Adapter owns a single production-big stream. Only ai_init allocates/reads. */
static void *g_blob,*g_model,*g_work;
static float *g_state;
int ai_init(const char*dir){
 if(!dir)return -1;
 char path[4096],selected[6]="big";
 int n=snprintf(path,sizeof(path),"%s/ai_engine.conf",dir);if(n<0||(size_t)n>=sizeof(path))return -1;
 FILE*config=fopen(path,"r");
 if(config){char line[256];int valid=1;while(fgets(line,sizeof(line),config)){
   size_t len=strlen(line);if(len==sizeof(line)-1&&line[len-1]!='\n'){valid=0;break;}
   char*p=line;while(isspace((unsigned char)*p))p++;if(!*p||*p=='#')continue;
   char*eq=strchr(p,'=');if(!eq){valid=0;break;}*eq++=0;char*end=p+strlen(p);while(end>p&&isspace((unsigned char)end[-1]))*--end=0;
   while(isspace((unsigned char)*eq))eq++;end=eq+strlen(eq);while(end>eq&&isspace((unsigned char)end[-1]))*--end=0;
   if(!strcmp(p,"model")){if(strcmp(eq,"big")&&strcmp(eq,"small")){valid=0;break;}strcpy(selected,eq);}
   /* Other route settings (e.g. ORT threads) do not create C worker threads. */
  }if(ferror(config))valid=0;fclose(config);if(!valid)return -4;
 }else if(errno!=ENOENT)return -4;
 n=snprintf(path,sizeof(path),"%s/%s.weights",dir,selected);if(n<0||(size_t)n>=sizeof(path))return -1;
 FILE*f=fopen(path,"rb");
 if(!f){n=snprintf(path,sizeof(path),"%s/c_infer/%s.weights",dir,selected);if(n<0||(size_t)n>=sizeof(path))return -1;f=fopen(path,"rb");}
 if(!f)return -2;
 if(fseek(f,0,SEEK_END)){fclose(f);return -2;}long length=ftell(f);if(length<=0){fclose(f);return -2;}rewind(f);
 void*blob=malloc((size_t)length),*model=malloc(ear_model_bytes()),*work=NULL;float*state=NULL;int rc=-3;
 if(!blob||!model)goto fail;
 if(fread(blob,1,(size_t)length,f)!=(size_t)length)goto fail;
 rc=ear_init(model,ear_model_bytes(),blob,(size_t)length);if(rc)goto fail;
 state=calloc(ear_state_floats(model),sizeof(float));work=malloc(ear_workspace_bytes(model));rc=-3;if(!state||!work)goto fail;
 fclose(f);free(g_work);free(g_state);free(g_model);free(g_blob);
 g_blob=blob;g_model=model;g_work=work;g_state=state;return 0;
 fail:fclose(f);free(work);free(state);free(model);free(blob);return rc;
}
void ai_reset(void){if(g_model)ear_reset(g_model,g_state);}
int ai_step(const float in[192],float out[96]){
 if(!in||!out)return -1;
 if(!g_model){memset(out,0,96*sizeof(float));return -1;}
 float planar[192];
 for(int i=0;i<96;i++){if(!isfinite(in[i*2])||!isfinite(in[i*2+1])){memset(out,0,96*sizeof(float));return -2;}planar[i]=in[i*2];planar[96+i]=in[i*2+1];}
 int rc=ear_step(g_model,planar,g_state,out,g_state,g_work);
 for(int i=0;i<96;i++)if(!isfinite(out[i])){memset(out,0,96*sizeof(float));return -3;}
 return rc;
}
