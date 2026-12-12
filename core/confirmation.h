#ifndef EARSHOT_CONFIRMATION_H
#define EARSHOT_CONFIRMATION_H
#include "safety.h"
/* Require a coherent harmonic pair. Whistles and kettles may fool a pitch
 * tracker, but isolated notes rarely have a stable second harmonic. */
typedef struct {
    unsigned siren[128], beep[128], pos, siren_total, beep_total, hold, tone_hold;
    SafetyClass active;
    unsigned beep_run, narrow[128], narrow_total;
} Confirmation;

/* Bounded two-bin DFT over the existing window, independently for each ear.
 * Reuse the oscillator for twice the frequency. */
static inline int harmonic(const Safety *s, double hz, double minimum) {
    double a=2*ES_PI*hz/ES_RATE, c=cos(a), d=sin(a), x=1,y=0;
    double re[2]={0},im[2]={0},hr[2]={0},hi[2]={0},power=1e-16;
    for(unsigned i=0;i<256;i++){
        unsigned j=(s->pos+i)&255;
        double u=x*x-y*y, v=2*x*y;
        for(unsigned e=0;e<2;e++){
            double z=s->history[e][j]*s->window[i];
            re[e]+=z*x; im[e]+=z*y; hr[e]+=z*u; hi[e]+=z*v; power+=z*z;
        }
        double tmp=x*c-y*d; y=x*d+y*c;x=tmp;
    }
    double first=0,second=0;
    for(unsigned e=0;e<2;e++){
        first+=re[e]*re[e]+im[e]*im[e];
        second+=hr[e]*hr[e]+hi[e]*hi[e];
    }
    return first>1e-7 && first>minimum*power && second>.010*first && second<.46*first;
}
/* Some devices have almost no second harmonic. Accept a smoothly
 * sweeping dominant pitch, or a complete high-frequency cadence, too. */
static inline int smooth_sweep(const Safety *s) {
    double f[32],lo=2000,hi=0;
    unsigned n=0;
    for(unsigned group=0;group<32;group++){
        double sum=0,min=2000,max=0;
        unsigned count=0;
        for(unsigned i=0;i<6;i++){
            unsigned j=(s->pitch_pos+64+6*group+i)&255;
            if(!s->tonal[j])continue;
            double hz=s->pitch[j];
            sum+=hz;count++;
            min=fmin(min,hz);max=fmax(max,hz);
        }
        if(count<5||max-min>250)continue;
        f[n]=sum/count;
        lo=fmin(lo,f[n]);hi=fmax(hi,f[n]);n++;
    }
    if(n<26||hi-lo<250||hi-lo>900)return 0;
    unsigned low=0,high=0,mid=0;
    for(unsigned i=0;i<n;i++){
        if(i && fabs(f[i]-f[i-1])>325)return 0;
        if(f[i]<lo+80)low++;
        else if(f[i]>hi-80)high++;
        else mid++;
    }
    return low>=5 && high>=5 && mid>=7;
}
static inline int confirm_pattern(Confirmation *c, const Safety *s, SafetyResult r) {
    unsigned t=(s->track_pos+127)&127, b=(s->alarm_pos+767)%768;
    unsigned pair=0, tone=0;
    for(int i=0;i<12 && !pair;i++){
        const SirenTrack *tr=s->tracks+i;
        double f=tr->frequency[t];
        if(tr->quality[t]>4 && tr->age>=4 && f>510 && f<1660)
            pair=harmonic(s,f,4);
    }
    if(s->alarm_gate[b] && s->last_alarm_ratio>2)
        tone=harmonic(s,s->alarm_bin[b],2);
    unsigned p=c->pos;
    c->siren_total+=pair; c->siren_total-=c->siren[p];c->siren[p]=pair;
    c->beep_total+=tone; c->beep_total-=c->beep[p];c->beep[p]=tone;
    c->narrow_total-=c->narrow[p];
    c->narrow[p]=s->alarm_gate[b] && s->last_alarm_ratio>12;
    c->narrow_total+=c->narrow[p];
    c->pos=(p+1)&127;
    int accept=r.class_id==SAFETY_SIREN ? c->siren_total>=76 || smooth_sweep(s) :
               r.class_id==SAFETY_HORN || c->beep_total>=20 ||
               (c->narrow_total>=35 || (c->narrow_total>=20 && !s->provisional && s->confirmed_class==r.class_id));
    if(r.active && r.hold_blocks==334 && accept){
        c->active=r.class_id;c->hold=334;
    }else if(c->hold && !--c->hold)c->active=SAFETY_NONE;
    /* A coherent high-pitched pulse can finish before a T3 or T4
     * pattern is distinguishable. Restore the room immediately, but
     * report it as an unclassified tone until the pattern is known. */
    c->beep_run=tone ? (c->beep_run<16?c->beep_run+1:16) : 0;
    if(c->beep_run>=8)c->tone_hold=167;
    else if(c->tone_hold)--c->tone_hold;
    return c->active ? (int)c->active : c->tone_hold ? 5 : 0;
}
#endif
