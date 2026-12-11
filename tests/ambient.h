#ifndef EARSHOT_AMBIENT_H
#define EARSHOT_AMBIENT_H
#include "../core/safety.h"
/* A short tonal onset opens the room as a precaution. It makes no class
 * decision. Preserve the full detector and its evidence as an independent test. */
static inline int ambient_candidate(const Safety *s) {
    if(s->blocks<5)return 0;
    int high=0,mid=0;
    double low=9000,top=0,prev=0;
    for(unsigned j=0;j<5;j++){
        unsigned i=(s->pitch_pos+255-j)%256;
        unsigned k=(s->alarm_pos+767-j)%768;
        high+=s->alarm_gate[k]>.5;
        double f=s->pitch[i];
        if(s->tonal[i]&&f>=470&&f<=1650&&(!prev||fabs(f-prev)<68)){
            low=fmin(low,f);top=fmax(top,f);mid++;
        }
        prev=f;
    }
    return (high==5&&s->last_alarm_ratio>18)||
           (mid==5&&s->last_tonality>.972&&top-low<85);
}
#endif
