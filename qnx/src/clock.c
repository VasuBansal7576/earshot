/* Align a kernel cycle count to the application's monotonic clock. Keep
 * the narrowest bracketing pair and report the width with the capture. */
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
int main(void) {
    uint64_t start=0, end=UINT64_MAX, ns=0;
    for(int i=0;i<64;i++){
        struct timespec t;
        uint64_t a=ClockCycles();
        if(clock_gettime(CLOCK_MONOTONIC,&t))return 1;
        uint64_t b=ClockCycles();
        if(b>=a && b-a<end-start){
            start=a;end=b;
            ns=(uint64_t)t.tv_sec*1000000000+t.tv_nsec;
        }
    }
    printf("{\"lo\":%llu,\"hi\":%llu,\"ns\":%llu,\"hz\":%llu}\n",
           (unsigned long long)start,(unsigned long long)end,(unsigned long long)ns,
           (unsigned long long)SYSPAGE_ENTRY(qtime)->cycles_per_sec);
    return 0;
}
