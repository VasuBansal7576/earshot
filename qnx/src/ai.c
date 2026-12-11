#include "runtime.h"
#include "ai_engine.h"
#include "agc.h"
#include <sys/neutrino.h>
#include <sys/procmgr.h>
#include <secpol/secpol.h>
#include <sys/socket.h>
#include <sys/mman.h>
#include <unistd.h>
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <errno.h>
#include <string.h>
/* Wrapper holds per-sample gain history for the engine's 64-sample shift. */
int main(int argc,char **argv){
 unsigned us=argc>1?(unsigned)strtoul(argv[1],0,10):1000;int small=argc>3&&!strcmp(argv[3],"small");
 es_setup(small?21:20,small?8:6);shared_maps m={0};m.ctl=es_map("/earshot-ctl",sizeof(shared_ctl),0,0);m.input=es_map("/earshot-input",sizeof(audio_ring),0,0);m.ai=es_map(small?"/earshot-ai-small":"/earshot-ai",sizeof(audio_ring),1,0);shared_ctl *c=m.ctl;
 int ch=es_channel(&m.ai->owner_pid,&m.ai->owner_chid);int out=es_connect(atomic_load(&c->out_pid),atomic_load(&c->out_chid));
 if(ai_init(argc>2?argv[2]:"/data/earshot/models"))es_die("ai_init");
 /* DAC confinement supplements ability drops. No output mapping exists in AI.
  * Read input/write AI mappings were opened before dropping to an unprivileged uid.
  * Socket denial additionally needs secpol; not claimed by this fallback. */
 uint32_t type=secpol_get_type_id(NULL,"earshot_ai_t");
 if(type!=SECPOL_INVALID_TYPE&&type!=0){
  /* The untyped development image predates policy push, so explicitly retain
   * only the right to enter this one restricted type after dropping uid. The
   * transition removes/locks this ability; no unrestricted type is reachable. */
  if(procmgr_ability(0,PROCMGR_ADN_NONROOT|PROCMGR_AOP_ALLOW|PROCMGR_AOP_SUBRANGE|PROCMGR_AOP_INHERIT_NO|PROCMGR_AID_SETTYPEID,(uint64_t)type,(uint64_t)type,PROCMGR_AID_EOL)<0)es_die("retain one-way type transition");
 }
 if(setgid(65534)<0||setuid(65534)<0)es_die("drop uid");
 errno=0;int transition=secpol_transition_type(NULL,"earshot_ai_t",SECPOL_TYPE_NAME);int transition_errno=errno;
 int secured=transition==0;
 fprintf(stderr,"secpol transition rc=%d errno=%d (%s) target_type=%u %s\n",transition,transition_errno,strerror(transition_errno),type,secured?"enforced":"DAC/ability fallback");
 if(!secured&&procmgr_ability(0,
 PROCMGR_ADN_ROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_PRIORITY,
 PROCMGR_ADN_NONROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_PRIORITY,
 PROCMGR_ADN_ROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_MEM_PHYS,
 PROCMGR_ADN_NONROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_MEM_PHYS,
 PROCMGR_ADN_ROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_MEM_PEER,
 PROCMGR_ADN_NONROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_MEM_PEER,
 PROCMGR_ADN_ROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_SETUID,
 PROCMGR_ADN_NONROOT|PROCMGR_AOP_DENY|PROCMGR_AOP_LOCK|PROCMGR_AID_SETUID,
 PROCMGR_AID_EOL)<0)es_die("ability drop");
 errno=0;int f=shm_open("/earshot-output",O_RDWR,0);fprintf(stderr,"denial output shm O_RDWR fd=%d errno=%d (%s)\n",f,errno,strerror(errno));if(f>=0)close(f);
 int output_denied=f<0;
 struct sched_param pr={.sched_priority=63};errno=0;int rr=sched_setscheduler(0,SCHED_FIFO,&pr);fprintf(stderr,"denial raise20to63 rc=%d errno=%d (%s)\n",rr,errno,strerror(errno));
 int raised63=rr==0;
 if(rr==0){pr.sched_priority=small?21:20;if(sched_setscheduler(0,SCHED_FIFO,&pr)<0)es_die("restore priority20");}
 pr.sched_priority=100;errno=0;rr=sched_setscheduler(0,SCHED_FIFO,&pr);fprintf(stderr,"denial raise20to100 rc=%d errno=%d (%s)\n",rr,errno,strerror(errno));
 if(rr==0){pr.sched_priority=small?21:20;if(sched_setscheduler(0,SCHED_FIFO,&pr)<0)es_die("restore priority20");}
 errno=0;int sock=socket(AF_INET,SOCK_STREAM,0);fprintf(stderr,"socket probe fd=%d errno=%d (requires secpol for denial)\n",sock,errno);if(sock>=0)close(sock);
 errno=0;int rootrc=setuid(0);fprintf(stderr,"denial regain uid0 rc=%d errno=%d (%s)\n",rootrc,errno,strerror(errno));
 errno=0;int maprc=mprotect(c,sizeof(*c),PROT_READ|PROT_WRITE);fprintf(stderr,"denial control mprotect RW rc=%d errno=%d (%s)\n",maprc,errno,strerror(errno));if(maprc==0)mprotect(c,sizeof(*c),PROT_READ);
 if(secured&&(!output_denied||raised63||sock>=0||rootrc==0||maprc==0)){fprintf(stderr,"SECURITY DENIAL CHECK FAILED\n");return 2;}
 EarshotAGC agc;earshot_agc_init(&agc,.00517173);double gain_hist[64];for(int i=0;i<64;i++)gain_hist[i]=1;
 uint64_t last=0,last_seq=0;struct _pulse p;fprintf(stderr,"AI ready pid=%d compute_us=%u\n",getpid(),us);atomic_store(&m.ai->heartbeat,es_now());atomic_store(&m.ai->ready_pid,getpid());
 for(;;){if(MsgReceivePulse(ch,&p,sizeof(p),0)<0)continue;if(p.code!=ES_PULSE_INPUT)continue;
  /* Skip stale requests when computation falls behind instead of extending backlog. */
  uint64_t id=atomic_load_explicit(&m.input->head,memory_order_acquire);if(id<=last)continue;
  audio_block raw,b;if(!es_get(m.input,id,&raw))continue;
  if(last&&(id!=last+1||raw.seq!=last_seq+1)){ai_reset();earshot_agc_init(&agc,.00517173);for(int i=0;i<64;i++)gain_hist[i]=1;}
  last=id;last_seq=raw.seq;float scaled[192],mono[96];double gain=earshot_agc_process(&agc,raw.audio,scaled);
  uint64_t step_begin=es_now();int ok=ai_step(scaled,mono);uint64_t step_end=es_now();uint64_t target=es_now()+(uint64_t)us*1000;
  /* Configurable compute occupation, never a wait in output. */
  while(es_now()<target){};
  if(ok){atomic_fetch_add(&m.ai->errors,1);continue;}
  b=raw;b.step_begin_ns=step_begin;b.step_end_ns=step_end;for(int i=0;i<96;i++)b.audio[i]=mono[i]/(float)(i<64?gain_hist[i]:gain);
  for(int i=0;i<64;i++)gain_hist[i]=gain;
  if(es_now()<atomic_load(&c->loud_until_ns))for(int i=0;i<96;i++)b.audio[i]*=100.0f;
  b.ready_ns=es_now();es_put(m.ai,&b);atomic_store(&m.ai->heartbeat,b.ready_ns);
  if(out<0)out=es_connect(atomic_load(&c->out_pid),atomic_load(&c->out_chid));if(out>=0)MsgSendPulse(out,small?21:20,ES_PULSE_READY,(int)id);
 }
}
