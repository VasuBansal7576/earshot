#include "runtime.h"
#include <sys/neutrino.h>
#include <sys/socket.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <stdlib.h>
#include <math.h>
/* Only IO owns the timer and input ring. Every socket is nonblocking.
 * Two queued complete packets precede the first input publication. */
int main(void){
 es_setup(61,1);shared_maps m=es_open(0,1,0,0,-1);shared_ctl *c=m.ctl;
 int ch=es_channel(&c->io_pid,&c->io_chid),self=es_connect(getpid(),ch);
 struct sigevent ev;SIGEV_PULSE_INIT(&ev,self,61,ES_PULSE_TICK,0);
 timer_t timer;if(timer_create(CLOCK_MONOTONIC,&ev,&timer)<0)es_die("timer_create");
 struct itimerspec ts={{0,ES_PERIOD_NS},{0,ES_PERIOD_NS}};if(timer_settime(timer,0,&ts,0)<0)es_die("timer_settime");
 int focusfd=es_listener(7002),focused=0,listenfd=es_listener(7000),fd=-1,ac=-1,sc=-1,oc=-1,smc=-1,started=0;
 typedef struct {wire_block main;float voice[96];} focus_packet;
 _Static_assert(sizeof(focus_packet)==1168,"focus packet layout");
 focus_packet queue[2],rx={0};wire_block tx[ES_RING];size_t packet_bytes=sizeof(wire_block);unsigned qh=0,qt=0,th=0,tt=0;
 size_t rn=0,tn=0;uint64_t id=0,last_out=0,previous_tick=0,last_seq=0,last_sent_seq=0;int have_seq=0,have_sent_seq=0;
 struct _pulse p;
 for(;;){if(MsgReceivePulse(ch,&p,sizeof(p),0)<0)continue;if(p.code!=ES_PULSE_TICK)continue;
  uint64_t now=es_now();atomic_fetch_add(&c->ticks,1);if(previous_tick&&now-previous_tick>ES_PERIOD_NS*2)atomic_fetch_add(&c->late_ticks,1);previous_tick=now;
  if(fd<0){fd=accept(listenfd,0,0);focused=0;
   if(fd<0){fd=accept(focusfd,0,0);focused=1;}
   packet_bytes=focused?sizeof(rx):sizeof(wire_block);
   if(fd>=0){es_nonblock(fd);rn=tn=0;qh=qt=th=tt=0;started=0;last_out=atomic_load(&m.output->head);have_seq=0;have_sent_seq=0;atomic_store(&c->active_id,0);fprintf(stderr,"connect %llu\n",(unsigned long long)now);}}
  if(fd>=0){
   for(int n=0;n<ES_RING&&qh-qt<2;n++){
    ssize_t k=recv(fd,(char *)&rx+rn,packet_bytes-rn,0);
    if(k>0){rn+=(size_t)k;if(rn==packet_bytes){if(have_seq&&rx.main.seq!=last_seq+1){fprintf(stderr,"nonconsecutive seq\n");close(fd);fd=-1;break;}last_seq=rx.main.seq;have_seq=1;queue[qh++%2]=rx;rn=0;}}
    else {if(k==0||(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR)){close(fd);fd=-1;atomic_store(&c->active_id,0);}break;}
   }
  }
  /* Output from preceding publication is ready before this lower-priority IO tick. */
  uint64_t oh=atomic_load_explicit(&m.output->head,memory_order_acquire);
  if(oh-last_out>ES_RING){atomic_fetch_add(&c->tx_drops,oh-last_out-ES_RING);last_out=oh-ES_RING;}
  while(last_out<oh){audio_block b;if(es_get(m.output,++last_out,&b)&&fd>=0){if(have_sent_seq&&b.seq==last_sent_seq)continue;last_sent_seq=b.seq;have_sent_seq=1;if(th-tt>=ES_RING){atomic_fetch_add(&c->tx_drops,1);close(fd);fd=-1;break;}tx[th%ES_RING].seq=b.seq;tx[th%ES_RING].host_ns=b.host_ns;memcpy(tx[th%ES_RING].audio,b.audio,sizeof(b.audio));th++;}}
  if(fd>=0)while(tt<th){ssize_t k=send(fd,(char *)&tx[tt%ES_RING]+tn,sizeof(wire_block)-tn,0);if(k>0){tn+=k;if(tn==sizeof(wire_block)){tt++;tn=0;}}else{if(k==0||(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR)){close(fd);fd=-1;}break;}}
  uint64_t previous=atomic_load(&c->active_id);
  /* Deadline output runs before a new input can replace the active id. */
  if(previous)es_notify(&oc,atomic_load(&c->out_pid),atomic_load(&c->out_chid),62,ES_PULSE_TICK,(int)previous);
  if(fd>=0){
   if(!started&&qh-qt>=2)started=1;
   if(started&&qh>qt){focus_packet *packet=&queue[qt++%2];wire_block *w=&packet->main;audio_block b={.id=++id,.seq=w->seq,.host_ns=w->host_ns,.arrival_ns=now};memcpy(b.audio,w->audio,sizeof(b.audio));
    if(focused){
     b.has_focus=1;
     for(int i=0;i<96;i++){
      float x=packet->voice[i];
      if(!isfinite(x)||fabsf(x)>1){b.has_focus=0;break;}
      b.focus[i]=x;
     }
    }
    if(now<atomic_load(&c->inject_until_ns)){for(int sample=0;sample<96;sample++){double t=((id-1)*96+sample)/16000.0;float x=.25*sin(2*3.141592653589793*(900*t-200/(2*3.141592653589793*.8)*cos(2*3.141592653589793*.8*t)));b.audio[2*sample]+=x;b.audio[2*sample+1]+=x;}}es_put(m.input,&b);atomic_store(&c->active_id,id);atomic_store(&c->last_input_ns,now);
    es_notify(&sc,atomic_load(&c->safety_pid),atomic_load(&c->safety_chid),63,ES_PULSE_INPUT,(int)id);
    es_notify(&ac,atomic_load(&m.ai->owner_pid),atomic_load(&m.ai->owner_chid),20,ES_PULSE_INPUT,(int)id);
    es_notify(&smc,atomic_load(&m.ai_small->owner_pid),atomic_load(&m.ai_small->owner_chid),21,ES_PULSE_INPUT,(int)id);
   }else if(started){atomic_fetch_add(&c->host_underruns,1); /* Keep output clock alive with held raw. */}
  }else atomic_store(&c->active_id,0);
 }
}
