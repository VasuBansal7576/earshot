#include "runtime.h"
#include <sys/neutrino.h>
#include <sys/socket.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <time.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>

/* Even nonblocking recv/send are synchronous IPC to io-sock. Keep that IPC
 * completely off the timer thread. Both queues have a single producer and
 * consumer. Slots are never reclaimed until the other side publishes tail. */
typedef struct {
    wire_block main;
    float voice[96];
} focus_packet;
_Static_assert(sizeof(focus_packet) == 1168, "focus packet layout");
typedef struct {
    focus_packet data;
    unsigned session;
    int focused;
} ingress;
typedef struct {
    wire_block data;
    unsigned session;
} egress;
static ingress rx[ES_RING];
static egress tx[ES_RING];
static _Atomic unsigned rx_head, rx_tail, tx_head, tx_tail, connected;
static int blocked(void) {
    return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR;
}

static void *transport(void *unused) {
    (void)unused;
    struct sched_param sp = {.sched_priority = 30};
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp))
        es_die("network priority");
    int plain = es_listener(7000), focus = es_listener(7002), fd = -1;
    unsigned session = 0, h = 0, t = 0;
    size_t rn = 0, tn = 0;
    int focused = 0, have_seq = 0;
    uint64_t last = 0;
    for (;;) {
        if (fd < 0) {
            fd = accept(plain, 0, 0);
            focused = 0;
            if (fd < 0) {
                fd = accept(focus, 0, 0);
                focused = 1;
            }
            if (fd < 0) {
                struct timespec ts = {0, 5000000};
                nanosleep(&ts, 0);
                continue;
            }
            es_nonblock(fd);
            rn = tn = 0;
            have_seq = 0;
            if (!++session)
                ++session;
            atomic_store(&connected, session);
        }
        for (int n = 0; n < ES_RING && h - atomic_load(&rx_tail) < ES_RING; n++) {
            ingress *slot = rx + h % ES_RING;
            size_t bytes = focused ? sizeof(focus_packet) : sizeof(wire_block);
            ssize_t k = recv(fd, (char *)&slot->data + rn, bytes - rn, 0);
            if (k < 0 && blocked())
                break;
            if (k <= 0)
                goto disconnected;
            rn += (size_t)k;
            if (rn == bytes) {
                uint64_t seq = slot->data.main.seq;
                if (have_seq && seq != last + 1)
                    goto disconnected;
                last = seq;
                have_seq = 1;
                rn = 0;
                slot->session = session;
                slot->focused = focused;
                atomic_store(&rx_head, ++h);
            }
        }
        while (t < atomic_load(&tx_head)) {
            egress *slot = tx + t % ES_RING;
            if (slot->session != session) {
                tn = 0;
                atomic_store(&tx_tail, ++t);
                continue;
            }
            ssize_t k = send(fd, (char *)&slot->data + tn, sizeof(wire_block) - tn, 0);
            if (k < 0 && blocked())
                break;
            if (k <= 0)
                goto disconnected;
            tn += (size_t)k;
            if (tn == sizeof(wire_block)) {
                tn = 0;
                atomic_store(&tx_tail, ++t);
            }
        }
        struct timespec ts = {0, 1000000};
        nanosleep(&ts, 0);
        continue;
    disconnected:
        atomic_store(&connected, 0);
        close(fd);
        fd = -1;
    }
    return NULL;
}
int main(void) {
    es_setup(61, 1);
    shared_maps m = es_open(0, 1, 0, 0, -1);
    shared_ctl *c = m.ctl;
    int ch = es_channel(&c->io_pid, &c->io_chid), self = es_connect(getpid(), ch);
    pthread_t thread;
    if (pthread_create(&thread, 0, transport, 0))
        es_die("transport thread");
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, self, 61, ES_PULSE_TICK, 0);
    timer_t timer;
    if (timer_create(CLOCK_MONOTONIC, &ev, &timer) < 0)
        es_die("timer_create");
    /* Request a per-timer hardware wakeup, leaving the system tick unchanged.
     * If a development image lacks the ability, expose the fallback in stats. */
    struct itimerspec tolerance = {{0, 0}, {0, 1}};
    atomic_store(&c->high_res_timer, timer_settime(timer, TIMER_TOLERANCE, &tolerance, 0) == 0);
    struct itimerspec ts = {{0, ES_PERIOD_NS}, {0, ES_PERIOD_NS}};
    if (timer_settime(timer, 0, &ts, 0) < 0)
        es_die("timer_settime");
    int ac = -1, sc = -1, oc = -1, smc = -1, started = 0, have_sent = 0, priming = 0;
    unsigned session = 0, t = 0, h = 0;
    uint64_t outstanding = 0;
    uint64_t id = 0, last_out = 0, previous_tick = 0, last_sent = 0;
    struct _pulse p;
    for (;;) {
        if (MsgReceivePulse(ch, &p, sizeof(p), 0) < 0 || p.code != ES_PULSE_TICK)
            continue;
        uint64_t now = es_now();
        atomic_fetch_add(&c->ticks, 1);
        if (previous_tick && now - previous_tick > ES_PERIOD_NS * 2)
            atomic_fetch_add(&c->late_ticks, 1);
        previous_tick = now;
        unsigned current = atomic_load(&connected);
        if (current != session) {
            session = current;
            started = have_sent = priming = 0;
            atomic_store(&c->active_id, 0);
            atomic_store(&c->streaming, 0);
            atomic_store(&c->focused, 0);
            atomic_store(&c->meter_mask, 0);
            for (int j = 0; j < 20; j++)
                atomic_store(&c->meter[j], 0);
            atomic_store(&c->multi_active, 0);
            atomic_store(&c->safety_class, 0);
            atomic_store(&c->safety_until_ns, 0);
            atomic_store(&c->input_rms, 0);
            atomic_store(&c->output_rms, 0);
            for (int j = 0; j < 20; j++)
                atomic_store(&c->levels[j], 0);
        }
        uint64_t previous = atomic_load(&c->active_id);
        /* One output pulse in flight at most. A deliberately demoted
         * output thread can be stalled for seconds. Do not enqueue hundreds
         * of copies of a held block and overwrite undelivered PCM on recovery.
         * Every tick without progress remains visible. Never spin or wait. */
        uint64_t completed = atomic_load(&m.output->head);
        int pending = outstanding > completed;
        if (previous && !pending) {
            if (es_notify(&oc, atomic_load(&c->out_pid), atomic_load(&c->out_chid), 62,
                          ES_PULSE_TICK, (int)previous))
                outstanding = completed + 1;
            else
                pending = 1;
        }
        if (pending && session)
            atomic_fetch_add(&c->blocked_ticks, 1);
        uint64_t oh = atomic_load(&m.output->head);
        if (oh - last_out > ES_RING) {
            atomic_fetch_add(&c->tx_drops, oh - last_out - ES_RING);
            last_out = oh - ES_RING;
        }
        while (last_out < oh) {
            audio_block b;
            if (!es_get(m.output, ++last_out, &b) || !session || b.session != session)
                continue;
            if (have_sent && b.seq == last_sent)
                continue;
            have_sent = 1;
            last_sent = b.seq;
            if (h - atomic_load(&tx_tail) >= ES_RING) {
                atomic_fetch_add(&c->tx_drops, 1);
                continue;
            }
            egress *slot = tx + h % ES_RING;
            slot->data.seq = b.seq;
            slot->data.host_ns = b.host_ns;
            slot->session = session;
            memcpy(slot->data.audio, b.audio, sizeof(slot->data.audio));
            atomic_store(&tx_head, ++h);
        }
        if (!session || pending)
            continue;
        unsigned end = atomic_load(&rx_head);
        while (t != end && rx[t % ES_RING].session != session) {
            if (atomic_load(&connected) != session)
                break;
            atomic_store(&rx_tail, ++t);
        }
        if (atomic_load(&connected) != session)
            continue;
        /* A full bridge primes two buffers. A one-block recording must also
         * finish: allow one period for its second packet, then start. */
        if (!started && end != t && (end - t >= 2 || priming++)) {
            started = 1;
            atomic_store(&c->streaming, 1);
            atomic_fetch_add(&c->source_sessions, 1);
        }
        if (!started)
            continue;
        if (t == end) {
            atomic_fetch_add(&c->host_underruns, 1);
            continue;
        }
        ingress *slot = rx + t % ES_RING;
        wire_block *w = &slot->data.main;
        audio_block b = {.id = ++id,
                         .seq = w->seq,
                         .host_ns = w->host_ns,
                         .arrival_ns = now,
                         .session = session};
        memcpy(b.audio, w->audio, sizeof(b.audio));
        /* Never allow non-finite frames to poison either recurrent model. */
        int invalid = 0;
        for (int i = 0; i < ES_SAMPLES; i++) {
            if (!isfinite(b.audio[i]) || fabsf(b.audio[i]) > 16.f) {
                b.audio[i] = 0;
                invalid = 1;
            }
        }
        if (invalid)
            atomic_fetch_add(&c->invalid_input, 1);
        atomic_fetch_add(&c->source_blocks, 1);
        if (slot->focused) {
            b.has_focus = 1;
            for (int i = 0; i < 96; i++) {
                float x = slot->data.voice[i];
                if (!isfinite(x) || fabsf(x) > 1) {
                    b.has_focus = 0;
                    break;
                }
                b.focus[i] = x;
            }
        }
        atomic_store(&rx_tail, ++t);
        if (now < atomic_load(&c->inject_until_ns)) {
            for (int sample = 0; sample < 96; sample++) {
                double at = ((id - 1) * 96 + sample) / 16000.0;
                float x = .25 * sin(2 * 3.141592653589793 *
                                    (900 * at - 200 / (2 * 3.141592653589793 * .8) *
                                                    cos(2 * 3.141592653589793 * .8 * at)));
                b.audio[2 * sample] += x;
                b.audio[2 * sample + 1] += x;
            }
        }
        es_put(m.input, &b);
        atomic_store(&c->active_id, id);
        atomic_store(&c->last_input_ns, now);
        es_notify(&sc, atomic_load(&c->safety_pid), atomic_load(&c->safety_chid), 63,
                  ES_PULSE_INPUT, (int)id);
        es_notify(&ac, atomic_load(&m.ai->owner_pid), atomic_load(&m.ai->owner_chid), 20,
                  ES_PULSE_INPUT, (int)id);
        es_notify(&smc, atomic_load(&m.ai_small->owner_pid), atomic_load(&m.ai_small->owner_chid),
                  21, ES_PULSE_INPUT, (int)id);
    }
}
