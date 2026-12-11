#include "runtime.h"
#include <stdio.h>
#include <time.h>
int main(int argc,char **argv){es_setup(10,0);shared_maps m=es_open(0,-1,-1,-1,0);FILE *f=fopen(argc>1?argv[1]:"/data/earshot/trace.jsonl","a");if(!f)es_die("trace fopen");uint64_t id=0;
 for(;;){uint64_t head=atomic_load_explicit(&m.trace->head,memory_order_acquire);if(head-id>ES_TRACE){atomic_fetch_add(&m.ctl->trace_lost,head-id-ES_TRACE);id=head-ES_TRACE;}while(id<head){trace_block b;if(es_trace_get(m.trace,++id,&b))fprintf(f,"{\"id\":%llu,\"seq\":%llu,\"arrival_ns\":%llu,\"ai_ready_ns\":%llu,\"finish_ns\":%llu,\"ladder\":%d,\"safety\":%d,\"host_repeat\":%d,\"ai_candidate\":%d,\"peak\":%.9g,\"gr_db\":%.5f,\"slack_ms\":%.6f}\n",(unsigned long long)b.id,(unsigned long long)b.seq,(unsigned long long)b.arrival_ns,(unsigned long long)b.ai_ready_ns,(unsigned long long)b.finish_ns,b.ladder,b.safety,b.host_repeat,b.ai_candidate,b.peak,b.gr_db,b.slack_ms);else atomic_fetch_add(&m.ctl->trace_lost,1);}fflush(f);struct timespec t={0,50000000};nanosleep(&t,0);}
}
