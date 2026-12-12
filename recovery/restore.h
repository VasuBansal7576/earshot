#ifndef EARSHOT_RESTORE_H
#define EARSHOT_RESTORE_H
#include "journal.h"

/* One QPLMS writer at a time. Check accidental changes including reordering.
 * An untrusted model can also write this checksum. It conveys no authority. */
static uint64_t fingerprint(const Context *c) {
    const unsigned char *p = (const unsigned char *)c;
    uint64_t a = 0, b = 0;
    for (size_t n = 0; n < sizeof(*c); n += 8) {
        uint64_t x;
        memcpy(&x, p + n, 8);
        a += x;
        b += a;
    }
    return a ^ ((b << 23) | (b >> 41));
}

static void forget(Journal *j) {
    atomic_store_explicit(&j->selected, 0, memory_order_release);
}

static unsigned prepare_page(Journal *j, const audio_block *raw, const EarshotAGC *level,
                             double gain, const float *state, unsigned pid) {
    unsigned n = atomic_load_explicit(&j->selected, memory_order_acquire) == 1 ? 1 : 0;
    Page *p = j->pages + n;
    Context *c = &p->data;
    c->id = raw->id;
    c->seq = raw->seq;
    c->stamp = raw->host_ns;
    c->arrival = raw->arrival_ns;
    c->session = raw->session;
    c->pid = pid;
    c->level = *level;
    c->previous_gain = gain;
    memcpy(c->state, state, sizeof(c->state));
    p->check = fingerprint(c);
    return n + 1;
}

static void save_page(Journal *j, const audio_block *raw, const EarshotAGC *level, double gain,
                      const float *state, unsigned pid) {
    if ((raw->seq + 1) % PERIOD != 0)
        return;
    unsigned complete = prepare_page(j, raw, level, gain, state, pid);
    /* The previously selected slot remains intact through a kill during the copy. */
    atomic_store_explicit(&j->selected, complete, memory_order_release);
}

static int valid_page(const Page *p, const audio_ring *input, const audio_block *head,
                      unsigned pid, uint64_t now) {
    const Context *c = &p->data;
    audio_block anchor;
    if (!c->pid || c->pid == pid || c->session != head->session || !c->session ||
        !c->id || c->id >= head->id || head->id - c->id > MAX_AGE ||
        head->seq <= c->seq || head->seq - c->seq != head->id - c->id ||
        (c->seq + 1) % PERIOD || !c->arrival || now < c->arrival ||
        now - c->arrival > FRESH_NS ||
        !es_get(input, c->id, &anchor) || c->id != anchor.id ||
        c->seq != anchor.seq || c->session != anchor.session ||
        c->stamp != anchor.host_ns || c->arrival != anchor.arrival_ns)
        return 0;
    EarshotAGC initial;
    earshot_agc_init(&initial, .00517173);
    const EarshotAGC *a = &c->level;
    if (a->target != initial.target || a->a != initial.a || a->b != initial.b ||
        !(a->power >= 0 && a->power <= 1.00001) ||
        !(a->gain_db >= -60 && a->gain_db <= 40) ||
        !(c->previous_gain >= .001 && c->previous_gain <= 100) ||
        c->previous_gain != pow(10, a->gain_db / 20) || p->check != fingerprint(c))
        return 0;
    for (int i = 0; i < CONTEXT_FLOATS; i++)
        if (!(fabsf(c->state[i]) <= 65536))
            return 0;
    return 1;
}

typedef struct {
    uint64_t checkpoint;
    unsigned steps;
} Progress;

/* Only on the first input of a fresh process. No writes into the result ring
 * during replay. The caller resets all state on failure. It also checks for a
 * mode change. The output process can keep using the backup at every tick. */
static int catch_up(Journal *j, const audio_ring *input, const shared_ctl *ctl, unsigned pid,
                    audio_block *raw, EarshotAGC *level, double gains[64], float *state,
                    Progress *done) {
    const uint64_t start = es_now();
    unsigned active = atomic_load_explicit(&j->selected, memory_order_acquire);
    if (j->format != JOURNAL_FORMAT || !active || active > 2 || !state ||
        !valid_page(j->pages + active - 1, input, raw, pid, start))
        return 0;
    const Context *c = &j->pages[active - 1].data;
    done->checkpoint = c->seq;
    *level = c->level;
    double gain = c->previous_gain;
    memcpy(state, c->state, sizeof(c->state));
    for (unsigned n = 0; n <= MAX_STEPS; n++) {
        uint64_t id = c->id + 1 + n;
        uint64_t head = atomic_load_explicit(&input->head, memory_order_acquire);
        if (id > head || head - id >= ES_RING || es_now() - start > CATCH_NS ||
            atomic_load(&ctl->multitrack) || !es_get(input, id, raw) || raw->id != id ||
            raw->session != c->session || raw->seq != c->seq + 1 + n)
            return 0;
        if (id == head) {
            for (int k = 0; k < 64; k++)
                gains[k] = gain;
            return 1;
        }
        if (n == MAX_STEPS)
            break;
        float scaled[192], unused[96];
        gain = earshot_agc_process(level, raw->audio, scaled);
        if (ai_step(scaled, unused))
            return 0;
        done->steps++;
        atomic_store(&j->results.heartbeat, es_now());
    }
    return 0;
}
#endif
