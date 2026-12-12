#include "runtime.h"
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <signal.h>
#include <stdlib.h>
#include <time.h>
static volatile sig_atomic_t stop;
static void stopping(int s){(void)s;stop=1;}
/* Only copy telemetry. QPLMS owns lifecycle on the secure image. */
static void publish(shared_maps *maps,audio_ring *ring,int small){
 shared_maps m=*maps;
 if(small){atomic_store(&m.ctl->small_pid,atomic_load(&ring->owner_pid));atomic_store(&m.ctl->small_chid,atomic_load(&ring->owner_chid));atomic_store(&m.ctl->small_ready_pid,atomic_load(&ring->ready_pid));}else{atomic_store(&m.ctl->ai_pid,atomic_load(&ring->owner_pid));atomic_store(&m.ctl->ai_chid,atomic_load(&ring->owner_chid));atomic_store(&m.ctl->ai_ready_pid,atomic_load(&ring->ready_pid));atomic_store(&m.ctl->ai_last_ns,atomic_load(&ring->heartbeat));atomic_store(&m.ctl->ai_errors,atomic_load(&ring->errors));}
}
static void observe(void){
 es_setup(15,0);
 shared_maps m=es_open(0,-1,0,-1,-1);
 int last[2]={0};
 while(!stop){
  for(int i=0;i<2;i++){
   audio_ring *ring=i?m.ai_small:m.ai;
   int pid=atomic_load(&ring->owner_pid);
   if(pid>1&&last[i]!=pid){
    if(last[i]){
     atomic_fetch_add(i?&m.ctl->small_restarts:&m.ctl->restarts,1);
     atomic_fetch_add(&m.ctl->event_serial,1);
    }
    last[i]=pid;
   }
   publish(&m,ring,i);
  }
  struct timespec ts={0,5000000};nanosleep(&ts,0);
 }
}
int main(int argc,char **argv){
 if(argc>1&&!strcmp(argv[1],"--observe")){signal(SIGTERM,stopping);observe();return 0;}
 if(argc>1&&!strcmp(argv[1],"--init")){
  const char *n[]={"/earshot-ctl","/earshot-input","/earshot-ai","/earshot-output","/earshot-trace","/earshot-ai-small"};for(int i=0;i<6;i++)shm_unlink(n[i]);
  shared_maps m=es_open(1,1,1,1,1);m.ctl->version=ES_VERSION;m.ctl->cfg=(pipeline_cfg){.speech_db=0,.rest_db=0,.ceiling_dbfs=-6,.fit_profile="normal"};strcpy(m.ctl->preset,"raw");strcpy(m.ctl->empathy,"normal");return 0;
 }
 int small=argc>2&&!strcmp(argv[2],"small");es_setup(15,0);shared_maps m=es_open(0,-1,0,-1,-1);audio_ring *ring=small?m.ai_small:m.ai;signal(SIGTERM,stopping);signal(SIGINT,stopping);unsigned attempt=0;
 while(!stop){uint64_t start=es_now();pid_t pid=fork();if(pid<0)es_die("fork");if(!pid){execl(small?"/data/earshot/earshot-ai-small":"/data/earshot/earshot-ai-big",small?"earshot-ai-small":"earshot-ai-big",argc>1?argv[1]:"1000",small?"/data/earshot/models/small":"/data/earshot/models/big",small?"small":"big",NULL);_exit(127);}
  fprintf(stderr,"spawn pid=%d attempt=%u at_ns=%llu\n",pid,attempt,(unsigned long long)start);fflush(stderr);
  while(!stop){publish(&m,ring,small);int status;pid_t r=waitpid(pid,&status,WNOHANG);if(r==pid){uint64_t dead=es_now();fprintf(stderr,"exit pid=%d status=%d observed_ns=%llu lifetime_ms=%.3f\n",pid,status,(unsigned long long)dead,(dead-start)/1e6);atomic_store(small?&m.ctl->small_pid:&m.ctl->ai_pid,0);break;}struct timespec t={0,10000000};nanosleep(&t,0);}
  if(stop){kill(pid,SIGCONT);kill(pid,SIGTERM);waitpid(pid,0,0);break;}atomic_fetch_add(small?&m.ctl->small_restarts:&m.ctl->restarts,1);atomic_fetch_add(&m.ctl->event_serial,1);attempt++;
  /* Bound a broken executable's restart rate. */
  if(es_now()-start<100000000ULL){struct timespec t={0,100000000};nanosleep(&t,0);}
 }
 return 0;
}
