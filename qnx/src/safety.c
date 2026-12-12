#include "runtime.h"
#include "safety_engine.h"
#include <sys/neutrino.h>
#include <math.h>
#include <time.h>
int main(void) {
    es_setup(63, 1);
    shared_maps m = es_open(0, 0, -1, -1, -1);
    shared_ctl *c = m.ctl;
    int ch = es_channel(&c->safety_pid, &c->safety_chid);
    safety_init();
    atomic_store(&c->safety_class, 0);
    atomic_store(&c->safety_until_ns, 0);
    struct _pulse p;
    uint64_t last = 0, last_seq = 0;
    unsigned session = 0;
    for (;;) {
        uint64_t timeout = 100000000;
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, 0, &timeout, 0);
        if (MsgReceivePulse(ch, &p, sizeof(p), 0) < 0) {
            if (es_now() >= atomic_load(&c->safety_until_ns))
                atomic_store(&c->safety_class, 0);
            continue;
        }
        uint64_t id = (uint32_t)p.value.sival_int;
        if (p.code != ES_PULSE_INPUT || id <= last)
            continue;
        audio_block b;
        if (!es_get(m.input, id, &b))
            continue;
        if (last && (id != last + 1 || b.seq != last_seq + 1 || b.session != session)) {
            safety_init();
            atomic_store(&c->safety_class, 0);
            atomic_store(&c->safety_until_ns, 0);
        }
        last = id;
        last_seq = b.seq;
        session = b.session;
        uint64_t now = es_now();
#ifndef STUB_SAFETY
        extern void safety_horn(int);
        safety_horn(atomic_load(&c->horn));
#endif
        int cls = safety_process(b.audio);
        if (cls) {
            int prev = atomic_load(&c->safety_class);
            if (!prev || prev != cls) {
                if (!prev)
                    atomic_fetch_add(&c->alarms, 1);
                atomic_store(&c->last_alarm_class, cls);
                struct timespec wall;
                clock_gettime(CLOCK_REALTIME, &wall);
                atomic_store(&c->last_alarm_unix, wall.tv_sec + wall.tv_nsec / 1e9);
                atomic_fetch_add(&c->event_serial, 1);
            }
            atomic_store(&c->safety_class, cls);
            atomic_store(&c->safety_until_ns, now + 250000000ULL);
        } else
            atomic_store(&c->safety_class, 0);
        atomic_store(&c->safety_result[id % ES_RING], cls);
        atomic_store(&c->safety_stamp[id % ES_RING], es_now());
        atomic_store_explicit(&c->safety_id[id % ES_RING], id, memory_order_release);
    }
}
