#include "ambient.h"
void run_ambient(const float *audio,unsigned n,unsigned char *result) {
    Safety s;
    safety_state_init(&s,0);
    for(unsigned i=0;i<n;i++){
        safety_state_process(&s,audio+192*i);
        result[i]=ambient_candidate(&s);
    }
}
