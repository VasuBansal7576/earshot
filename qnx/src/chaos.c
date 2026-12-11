#include "runtime.h"
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <signal.h>
#include <unistd.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <stdarg.h>

/* The load generators inherit stderr. Emit each short record in one write
 * so an unbuffered character stream cannot interleave multiple processes. */
static void record(const char *format, ...) {
 char line[384];
 va_list args;
 va_start(args,format);
 int len=vsnprintf(line,sizeof line,format,args);
 va_end(args);
 if(len<=0||(size_t)len>=sizeof line)return;
 ssize_t written;
 do { written=write(STDERR_FILENO,line,(size_t)len); } while(written<0&&errno==EINTR);
}
int main(int argc,char **argv){
 if(argc>1){unsigned mask=argc>2?(unsigned)strtoul(argv[2],0,0):0;es_setup(atoi(argv[1]),mask);record("hog_start pid=%d priority=%s mask=0x%x at_ns=%llu\n",getpid(),argv[1],mask,(unsigned long long)es_now());uint64_t end=es_now()+5000000000ULL;volatile double x=1;while(es_now()<end)x=x*1.00000001+.00000001;record("hog_end pid=%d at_ns=%llu\n",getpid(),(unsigned long long)es_now());return x<0;}
 es_setup(10,0);shared_maps m=es_open(0,-1,-1,-1,-1);shared_ctl *c=m.ctl;int ch=es_channel(&c->chaos_pid,&c->chaos_chid);struct _pulse p;pid_t stopped=0;uint64_t resume=0;
 for(;;){uint64_t timeout=100000000;TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_RECEIVE,0,&timeout,0);int r=MsgReceivePulse(ch,&p,sizeof(p),0);uint64_t now=es_now();if(stopped&&now>=resume){int rc=kill(stopped,SIGCONT);record("{\"action\":\"resume_ai\",\"pid\":%d,\"rc\":%d,\"errno\":%d,\"at_ns\":%llu}\n",stopped,rc,rc<0?errno:0,(unsigned long long)now);stopped=0;}
  while(waitpid(-1,0,WNOHANG)>0){}if(r<0||p.code!=ES_PULSE_CHAOS)continue;int action=p.value.sival_int;atomic_store(&c->chaos_action,action);int pid=atomic_load(&c->ai_pid),rc=0,err=0;
  if(action==1||action==2){rc=pid>0?kill(pid,action==1?SIGKILL:SIGSTOP):-1;err=rc<0?errno:0;if(action==2&&!rc){stopped=pid;resume=now+2000000000ULL;}}
  if(action==3){for(int i=1;i<4;i++){pid_t child=fork();if(!child){char mask[16];snprintf(mask,sizeof(mask),"%u",1u<<i);execl("/data/earshot/earshot-chaos","earshot-chaos","21",mask,NULL);_exit(127);}if(child<0){rc=-1;err=errno;}}}
  if(action==4)atomic_store(&c->loud_until_ns,now+1000000000ULL);
  if(action==5)atomic_store(&c->inject_until_ns,now+3000000000ULL);
  record("{\"action\":%d,\"pid\":%d,\"rc\":%d,\"errno\":%d,\"at_ns\":%llu,\"silent_blocks\":%llu}\n",action,pid,rc,err,(unsigned long long)now,(unsigned long long)atomic_load(&c->silent_blocks));atomic_fetch_add(&c->event_serial,1);
 }
}
