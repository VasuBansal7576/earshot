#include "runtime.h"
#include <sys/neutrino.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
static pipeline_cfg engine_cfg(pipeline_cfg cfg){
 /* Phone protocol -60 dB means mute; core engine uses -120 for exact zero. */
 if(cfg.speech_db<=-60)cfg.speech_db=-120;if(cfg.rest_db<=-60)cfg.rest_db=-120;return cfg;
}
int main(void){
 es_setup(62,1);shared_maps m=es_open(0,0,0,1,1);shared_ctl *c=m.ctl;
 int ch=es_channel(&c->out_pid,&c->out_chid);pipeline_cfg cfg=engine_cfg(c->cfg);unsigned cv=atomic_load(&c->cfg_version);pipeline_init(&cfg);
 uint64_t last=0,tr=0,output_id=0,last_seq=0;int have_seq=0;struct _pulse p;
 for(;;){if(MsgReceivePulse(ch,&p,sizeof(p),0)<0)continue;if(p.code!=ES_PULSE_TICK)continue;
  uint64_t id=(uint32_t)p.value.sival_int;if(!id)continue;int host_repeat=id==last;
  audio_block raw,ai,b,big,small;if(!es_get(m.input,id,&raw))continue;last=id;
  uint64_t begin=es_now(),deadline=raw.arrival_ns+ES_PERIOD_NS;
  /* Arrival must precede the source block's fixed deadline, even if output wakes late. */
  int big_present=!host_repeat&&es_get(m.ai,id,&big),small_present=!host_repeat&&es_get(m.ai_small,id,&small);
  int big_status=big_present?(big.ready_ns<=deadline?1:2):0,small_status=small_present?(small.ready_ns<=deadline?1:2):0;
  int ready=big_status==1;int ai_src=ready?2:0;if(ready)ai=big;
  if(!ready&&small_status==1){ready=1;ai_src=1;ai=small;}
  if(!ready&&!host_repeat)atomic_fetch_add(&c->ai_misses,1);
  unsigned v=atomic_load_explicit(&c->cfg_version,memory_order_acquire);
  if(!(v&1)&&v!=cv){pipeline_cfg next=c->cfg;atomic_thread_fence(memory_order_acquire);if(v==atomic_load(&c->cfg_version)){cfg=engine_cfg(next);cv=v;pipeline_configure(&cfg);}}
  if(!host_repeat){if(have_seq&&raw.seq!=last_seq+1){
   /* Flush 64-sample alignment +129-tap FIR support without rebuilding cached
    * profiles in the deadline path. Scratch blocks are never published. */
   float zero[192]={0},scratch[192];pipeline_stats discarded;
   for(int flush=0;flush<3;flush++)pipeline_process(zero,NULL,0,0,scratch,&discarded);
  }last_seq=raw.seq;have_seq=1;}
  int safety=atomic_load(&c->safety_class);pipeline_stats st={0};b=raw;
  pipeline_process(raw.audio,ready?ai.audio:NULL,ai_src,safety,b.audio,&st);
  uint64_t finish=es_now();b.id=++output_id;b.ready_ns=finish;es_put(m.output,&b);
  atomic_fetch_add(&c->output_blocks,1);atomic_store(&c->last_output_ns,finish);atomic_store(&c->ladder,st.ladder_step);
  atomic_store(&c->input_rms,st.input_rms);atomic_store(&c->output_rms,st.output_rms);atomic_store(&c->peak,st.peak);atomic_store(&c->gr_db,st.gain_reduction_db);
  atomic_store(&c->slack_ms,6.0-(double)(finish-begin)/1e6);unsigned spos=atomic_load(&c->slack_pos);atomic_store(&c->slack_history[spos%20],6.0-(double)(finish-begin)/1e6);atomic_store(&c->slack_pos,spos+1);if(st.clamped)atomic_fetch_add(&c->clamped,1);
  int nonzero=0;for(int i=0;i<ES_SAMPLES;i++)if(b.audio[i]!=0)nonzero=1;if(!nonzero)atomic_fetch_add(&c->silent_blocks,1);
  trace_block t={.id=++tr,.seq=raw.seq,.arrival_ns=raw.arrival_ns,.ai_ready_ns=ready?ai.ready_ns:0,.finish_ns=finish,.ladder=st.ladder_step,.safety=safety,.host_repeat=host_repeat,.ai_candidate=ai_src,.big_status=big_status,.small_status=small_status,.big_ready_ns=big_present?big.ready_ns:0,.small_ready_ns=small_present?small.ready_ns:0,.peak=st.peak,.gr_db=st.gain_reduction_db,.slack_ms=6.0-(double)(finish-begin)/1e6};es_trace_put(m.trace,&t);
 }
}
