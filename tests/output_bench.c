/* Unpaced wall cost of the deployed DSP adapter. The hash covers every
 * output sample. Never use this result as a scheduler latency measurement. */
#define _POSIX_C_SOURCE 200809L
#include "../core/adapter.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <string.h>
static uint64_t now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static int cmp(const void *a, const void *b) {
    uint64_t x=*(const uint64_t *)a,y=*(const uint64_t *)b;
    return (x>y)-(x<y);
}
int main(void) {
    enum { N=30000 };
    static uint64_t dt[N];
    const char *names[]={"normal","moderate","switching"};
    static float x[192],voice[96],out[192];
    for(int k=0;k<3;k++) {
        pipeline_cfg cfg={6,-20,-6,"normal"};
        pipeline_stats st;
        if(k==1)strcpy(cfg.fit_profile,"moderate");
        pipeline_init(&cfg);
        uint32_t rnd=431;
        uint64_t hash=14695981039346656037ULL;
        for(int b=0;b<N;b++) {
            if(k==2 && !(b%137)){
                strcpy(cfg.fit_profile,(b/137)%2?"moderate":"normal");
                pipeline_configure(&cfg);
            }
            for(int i=0;i<192;i++) {
                rnd=rnd*1664525u+1013904223u;
                x[i]=((double)rnd/4294967296.-.5)*.12;
                if(i<96)voice[i]=x[i]*.6f;
            }
            int src=(b%41==0)?0:(b%7==0)?1:2;
            uint64_t a=now_ns();
            pipeline_process(x,src?voice:NULL,src,0,out,&st);
            dt[b]=now_ns()-a;
            for(size_t i=0;i<sizeof(out);i++) {
                hash^=((const unsigned char *)out)[i];
                hash*=1099511628211ULL;
            }
        }
        qsort(dt,N,sizeof(dt[0]),cmp);
        printf("{\"profile\":\"%s\",\"n\":%d,\"median_ns\":%llu,\"p99_ns\":%llu,\"max_ns\":%llu,\"fnv1a\":\"%016llx\"}\n",
           names[k],N,(unsigned long long)dt[N/2],(unsigned long long)dt[N*99/100],
           (unsigned long long)dt[N-1],(unsigned long long)hash);
    }
    return 0;
}
