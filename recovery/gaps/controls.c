/* Host-only input ring, clock and engine controls. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "fill.h"
#ifdef REAL
#include "ai_engine.c"
#else
static int error, moving;
#endif
static audio_ring r;
static shared_ctl c;
static EarshotAGC level;
static double history[64];
static uint64_t tick;
static unsigned count;
static int timeout;
static audio_block head;

uint64_t es_now(void) {
    tick += timeout ? GAP_BUDGET_NS + 1 : 500;
    return tick;
}
static audio_block push(uint64_t id) {
    audio_block b = {.id=id, .session=7, .seq=id-1, .arrival_ns=tick};
    for (int j=0; j<192; ++j)
        b.audio[j] = .08f*(float)cos(.04*(id*192+j)) + .03f*(float)sin(.011*j);
    r.slot[id%ES_RING].value=b;
    r.slot[id%ES_RING].guard=2*id;
    r.head=id;
    return b;
}
int es_get(const audio_ring *p, uint64_t id, audio_block *b) {
    assert(p==&r);
    if (r.slot[id%ES_RING].guard!=id*2) return 0;
    *b=r.slot[id%ES_RING].value;
    return 1;
}
static int attempt(void) {
    return fill_gap(&r, &c, 18, 17, 7, &head, &level, history, &count);
}
#ifndef REAL
int ai_step(const float input[192], float result[96]) {
    memcpy(result,input,96*sizeof(float));
    if (moving>0) { --moving; push(r.head+1); }
    return error;
}
static void reset(void) {
    c.multitrack=0;
    error=moving=timeout=0;
    tick=1999111222;
    for (unsigned i=16; i<=21; ++i) head=push(i);
    earshot_agc_init(&level,.00517173);
}
int main(void) {
    reset(); assert(attempt() && count==2 && head.id==21);
    reset(); moving=3; assert(attempt() && count==5 && head.id==24);
    reset(); moving=4; assert(attempt() && count==6 && head.id==25);
    reset(); moving=50; assert(!attempt() && count==6);
    reset(); head=push(19); assert(!attempt() && !count);
    reset(); head=push(24); assert(!attempt() && !count);
    reset(); r.head+=64; assert(!attempt() && !count);
    reset(); head.seq++; assert(!attempt() && !count);
    reset(); head.session++; assert(!attempt() && !count);
    reset(); r.slot[20].value.session++; assert(!attempt() && count==1);
    reset(); r.slot[20].value.seq++; assert(!attempt() && count==1);
    reset(); r.slot[20].value.id++; assert(!attempt() && count==1);
    reset(); r.slot[20].guard++; assert(!attempt() && count==1);
    reset(); c.multitrack=1; assert(!attempt() && !count);
    reset(); error=-1; assert(!attempt() && !count);
    reset(); timeout=1; assert(!attempt() && !count);
    reset(); tick+=GAP_STALE_NS; assert(!attempt() && !count);
    puts("PASS overwrite, advancing head, identity, stale, load, limits, mode and failure controls.");
    return 0;
}
#else
static double infer(audio_block b, float y[96]) {
    float x[192];
    double gain=earshot_agc_process(&level,b.audio,x);
    assert(!ai_step(x,y));
    return gain;
}
int main(int argc, char **argv) {
    assert(argc==2 && !ai_init(argv[1]));
    size_t size=sizeof(float)*ear_state_floats(g_model);
    float *expected=malloc(size), ref[96], actual[96];
    assert(expected);
    for (unsigned missed=1; missed<=4; ++missed) {
        double gain=0;
        ai_reset();
        earshot_agc_init(&level,.00517173);
        for (unsigned i=1; i<=18+missed; ++i)
            gain=infer(push(i),ref);
        unsigned marker=19+missed;
        double next=infer(push(marker),ref);
        EarshotAGC want=level;
        memcpy(expected,g_state,size);
        ai_reset();
        earshot_agc_init(&level,.00517173);
        for (unsigned i=1; i<=18; ++i) infer(push(i),actual);
        for (unsigned i=19; i<=marker; ++i) head=push(i);
        assert(attempt() && count==missed && head.id==marker);
        for (int i=0;i<64;i++) assert(history[i]==gain);
        assert(infer(head,actual)==next);
        assert(!memcmp(g_state,expected,size));
        assert(!memcmp(&want,&level,sizeof(level)));
        assert(!memcmp(ref,actual,sizeof(ref)));
    }
    free(expected);
    printf("PASS 1 to 4 missing steps. %zu state values, 64 gains and 96 outputs all exact.\n",size/sizeof(float));
    return 0;
}
#endif
