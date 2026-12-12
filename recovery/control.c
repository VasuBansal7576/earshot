/* No guest, microphone, model download or playback. With REAL defined, exercise
 * the measured Arm estimator as well as the synthetic expiration cases. */
#include <assert.h>
#include <stdio.h>
#include "ai_engine.h"
#include "restore.h"

static Journal j;
static shared_ctl ctl;
static audio_ring input;
static float *nn;
static int timeout;
static uint64_t now;

#ifdef REAL
float *continuation_state(void);
#else
static int calls, advance;
static float toy[CONTEXT_FLOATS];
#endif

uint64_t es_now(void) {
    now += timeout ? CATCH_NS + 1 : 1000;
    return now;
}
static audio_block sample(uint64_t i) {
    audio_block x = {.id = i, .seq = i - 1, .arrival_ns = i * ES_PERIOD_NS,
                     .session = 2, .host_ns = i * 10000000};
    for (int k = 0; k < 192; k++)
        x.audio[k] = (float)(.12 * sin(.02 * (k + i * 192)) + .04 * cos(.05 * k));
    return x;
}
int es_get(const audio_ring *r, uint64_t id, audio_block *b) {
    assert(r == &input);
    const audio_slot *s = &r->slot[id % ES_RING];
    if (atomic_load(&s->guard) != id * 2) return 0;
    *b = s->value;
    return 1;
}
static void push(uint64_t id) {
    audio_slot *s = &input.slot[id % ES_RING];
    s->value = sample(id);
    atomic_store(&s->guard, 2 * id);
    atomic_store(&input.head, id);
}
#ifndef REAL
void ai_reset(void) { memset(nn, 0, CONTEXT_FLOATS * sizeof(float)); }
int ai_step(const float in[192], float out[96]) {
    nn[0] = .5f * nn[0] + in[0];
    for (int k = 0; k < 96; k++)
        out[k] = nn[0] + in[k * 2];
    if (advance > 0 && ++calls <= advance) push(atomic_load(&input.head) + 1);
    return advance < 0;
}
#endif
static EarshotAGC level;
static double gains[64];
static Progress trial;
static audio_block raw;
static int resume(void) {
    trial = (Progress){0};
    now = atomic_load(&input.head) * ES_PERIOD_NS + 100;
    raw = sample(atomic_load(&input.head));
    ai_reset();
    return catch_up(&j, &input, &ctl, 200, &raw, &level, gains, nn, &trial);
}
int main(int argc, char **argv) {
#ifdef REAL
    assert(argc == 2 && !ai_init(argv[1]));
    nn = continuation_state();
    assert(nn);
#else
    (void)argv;
    assert(argc == 1);
    nn = toy;
#endif
    j.format = JOURNAL_FORMAT;
    forget(&j);
    EarshotAGC expected;
    earshot_agc_init(&expected, .00517173);
    double gain = 0, before = 0;
    static float reference[CONTEXT_FLOATS];
    float x[192], y[96], actual[96];
    for (uint64_t id = 1; id <= 48; id++) {
        push(id);
        audio_block p = sample(id);
        if (id == 48) before = gain;
        gain = earshot_agc_process(&expected, p.audio, x);
        assert(!ai_step(x, y));
        if (id <= 24) save_page(&j, &p, &expected, gain, nn, 100);
        if (id == 32) {
            unsigned incomplete = prepare_page(&j, &p, &expected, gain, nn, 100);
            assert(incomplete != j.selected);
            memset(&j.pages[incomplete - 1], 0x5a, sizeof(Page) / 2);
        }
    }
    memcpy(reference, nn, sizeof(reference));
    assert(resume() && raw.id == 48 && trial.steps == 23 && trial.checkpoint == 23);
    assert(atomic_load(&j.results.head) == 0);
    for (int i = 0; i < 64; i++) assert(gains[i] == before);
    assert(earshot_agc_process(&level, raw.audio, x) == gain);
    assert(!ai_step(x, actual) && !memcmp(y, actual, sizeof(y)));
    assert(!memcmp(&expected, &level, sizeof(level)));
    assert(!memcmp(reference, nn, sizeof(reference)));
    printf("PASS 23 replayed inputs, 64 gains, 109000 states and 96 next samples match exactly.\n");
#ifndef REAL
    unsigned active = j.selected;
    Page *p = j.pages + active - 1;
    static Page saved;
    saved = *p;
    j.format++; assert(!resume()); j.format--;
    forget(&j); assert(!resume());
    j.selected = 3; assert(!resume()); j.selected = active;
    ctl.multitrack = 1; assert(!resume()); ctl.multitrack = 0;
    p->check++; assert(!resume()); *p = saved;
#define REJECT(field, value) do { p->data.field = (value); p->check = fingerprint(&p->data); \
    assert(!resume()); *p = saved; } while (0)
    REJECT(id, 23); REJECT(seq, 15); REJECT(session, 1);
    REJECT(stamp, 0); REJECT(arrival, 99999); REJECT(pid, 200);
    REJECT(state[123], NAN); REJECT(state[1], INFINITY);
    REJECT(level.power, -.2); REJECT(level.a, 0); REJECT(previous_gain, .1);
#undef REJECT
    input.slot[32].value.session++; assert(!resume()); input.slot[32].value.session--;
    input.slot[32].value.seq++; assert(!resume()); input.slot[32].value.seq--;
    input.slot[32].guard = 0; assert(!resume()); input.slot[32].guard = 64;
    input.slot[24].guard = 0; assert(!resume()); input.slot[24].guard = 48;
    assert(!valid_page(p, &input, &raw, 200, p->data.arrival + FRESH_NS + 1));
    advance = -1; assert(!resume()); advance = 0;
    timeout = 1; assert(!resume()); timeout = 0;
    advance = 5; calls = 0;
    assert(resume() && trial.steps == 28 && raw.id == 53);
    advance = 1000; calls = 0;
    assert(!resume() && trial.steps == MAX_STEPS && !j.results.head);
    advance = 0;
    assert(!resume() && !trial.steps);
    puts("PASS cold, incomplete, stale, corrupt, nonfinite, discontinuous, timed-out and overloaded replay.");
#endif
    return 0;
}
