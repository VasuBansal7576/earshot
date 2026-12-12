/* Standalone sound-device transport for a finite, private QNX VM trial.
 * No TCP audio. Direct shared-memory and pulse hand-off to Earshot workers.
 * The host verifies a separate disposable VM before launching this process. */
#include "virtio_snd.h"
#include "frame_clock.h"
#include "../include/runtime.h"
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    uint64_t captured, published, decided, submitted;
    unsigned queued;
} point;

enum { MAX_PERIODS = 10000 };
_Static_assert(SND_FRAMES == ES_FRAMES, "96-frame hardware period");
static volatile sig_atomic_t stopping;
static pcm_period rx[MAX_PERIODS], tx[MAX_PERIODS];
static point marks[MAX_PERIODS];
static shared_maps m;
static int main_connection = -1, backup_connection = -1, safety_connection = -1,
           out_connection = -1;

static void halt(int sig) {
    (void)sig;
    stopping = 1;
}
static _Noreturn void fail(const char *reason) {
    fprintf(stderr, "trial failed: %s\n", reason);
    exit(3);
}
static void connect_graph(void) {
    m = es_open(0, 1, 0, 0, -1);
    shared_ctl *c = m.ctl;
    if (atomic_load(&c->streaming) || atomic_load(&c->source_blocks) ||
        atomic_load(&m.input->head) || atomic_load(&m.output->head) ||
        atomic_load(&c->ai_ready_pid) <= 1 || atomic_load(&c->small_ready_pid) <= 1)
        fail("fresh test image and two ready workers required");
    int io_pid = atomic_load(&c->io_pid);
    if (io_pid <= 1 || kill(io_pid, 0) == 0 || errno != ESRCH)
        fail("original network owner still active");
    es_channel(&c->io_pid, &c->io_chid);
    atomic_store(&c->streaming, 1);
    atomic_fetch_add(&c->source_sessions, 1);
}

static void publish(unsigned index) {
    shared_ctl *c = m.ctl;
    audio_block b = {.id = index + 1, .session = 1, .seq = index, .host_ns = marks[index].captured};
    for (int j = 0; j < ES_SAMPLES; j++)
        b.audio[j] = rx[index].audio[j] / 32768.f;
    b.arrival_ns = marks[index].published = es_now();
    es_put(m.input, &b);
    atomic_store(&c->active_id, b.id);
    atomic_store(&c->last_input_ns, b.arrival_ns);
    atomic_fetch_add(&c->source_blocks, 1);
    atomic_fetch_add(&c->ticks, 1);
    if (!es_notify(&safety_connection, atomic_load(&c->safety_pid), atomic_load(&c->safety_chid),
                   63, ES_PULSE_INPUT, (int)b.id))
        fail("monitor pulse");
    es_notify(&main_connection, atomic_load(&m.ai->owner_pid), atomic_load(&m.ai->owner_chid), 20,
              ES_PULSE_INPUT, (int)b.id);
    es_notify(&backup_connection, atomic_load(&m.ai_small->owner_pid),
              atomic_load(&m.ai_small->owner_chid), 21, ES_PULSE_INPUT, (int)b.id);
}
static void release(unsigned id) {
    shared_ctl *c = m.ctl;
    if (!es_notify(&out_connection, atomic_load(&c->out_pid), atomic_load(&c->out_chid), 62,
                   ES_PULSE_TICK, (int)id))
        fail("output pulse");
}
static void collect(unsigned index) {
    audio_block b;
    if (!es_get(m.output, index + 1, &b) || b.seq != index || b.session != 1 ||
        b.arrival_ns != marks[index].published)
        fail("output stream identity");
    marks[index].decided = es_now();
    for (int j = 0; j < ES_SAMPLES; j++) {
        float sample = b.audio[j];
        if (!isfinite(sample) || fabsf(sample) > .501188f)
            fail("digital bound");
        tx[index].audio[j] = (int16_t)lrintf(sample * 32768.f);
    }
}
static void save(const char *name, const pcm_period *data, unsigned n) {
    FILE *f = fopen(name, "wb");
    if (!f || fwrite(data, sizeof(*data), n, f) != n || fclose(f))
        fail("recording");
}
static void finish(unsigned n, unsigned peak_depth, unsigned stalls) {
    device_stats s = snd_counts();
    if (s.capture != n || s.playback != n)
        fail("completion count");
    save("capture.s16", rx, n);
    save("playback.s16", tx, n);
    FILE *log = fopen("device.csv", "w");
    if (!log)
        fail("report");
    fputs("period,capture_ns,publish_ns,observed_ns,submit_ns,tx_pending\n", log);
    for (unsigned i = 0; i < n; i++) {
        point p = marks[i];
        fprintf(log, "%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u\n", i, p.captured,
                p.published, p.decided, p.submitted, p.queued);
    }
    if (fclose(log))
        fail("close report");
    printf("{\"mmio\":%u,\"rate\":%u,\"channels\":%u,\"capture\":%u,\"playback\":%u,"
           "\"events\":%u,\"xruns_reported\":%u,\"max_backlog\":%u,\"empty_tx_observations\":%u}\n",
           s.version, s.rate, s.channels, s.capture, s.playback, s.events, s.xruns, peak_depth,
           stalls);
}
int main(int argc, char **argv) {
    if (argc != 4 ||
        (strcmp(argv[1], "wire") && strcmp(argv[1], "graph") && strcmp(argv[1], "stall")))
        fail("usage: audio-trial wire|graph|stall PERIODS INITIAL_DEPTH");
    char *tail;
    unsigned long requested = strtoul(argv[2], &tail, 10);
    if (*tail || requested < 100 || requested > MAX_PERIODS)
        fail("invalid count");
    unsigned n = (unsigned)requested;
    unsigned long depth = strtoul(argv[3], &tail, 10);
    if (*tail || depth < 1 || depth > SND_PERIODS)
        fail("invalid initial depth");
    int graph = strcmp(argv[1], "wire") != 0;
    int stall = !strcmp(argv[1], "stall");
    signal(SIGTERM, halt);
    signal(SIGHUP, halt);
    signal(SIGINT, halt);
    es_setup(61, 1);
    snd_open();
    if (graph)
        connect_graph();
    unsigned read = 0, posted = 0, requested_out = 0, done = 0, wrote = 0, peak_depth = 0,
             stalls = 0;
    int empty = 0;
    uint64_t started = es_now(), next = 0, epoch = 0;
    puts("DEVICE_READY");
    fflush(stdout);
    snd_start();
    while (!stopping) {
        snd_poll();
        if (wrote && wrote < n && !snd_outstanding()) {
            if (!empty)
                stalls++;
            empty = 1;
        } else
            empty = 0;
        if (wrote == n && !snd_outstanding())
            break;
        while (read < n && snd_read(&rx[read])) {
            marks[read].captured = es_now();
            if (!graph) {
                tx[read] = rx[read];
                done = read + 1;
            }
            read++;
        }
        uint64_t now = es_now();
        if (now - started > (uint64_t)n * ES_PERIOD_NS + 5000000000ull)
            fail("device drain timeout");
        if (graph && read >= depth) {
            if (!epoch)
                next = epoch = now;
            if (now >= next && requested_out == done) {
                if (posted > requested_out)
                    release(++requested_out);
                if (posted < read) {
                    publish(posted++);
                    next = release_at(epoch, posted, marks[posted - 1].published);
                    if (stall && posted == n / 2) {
                        /* Controlled scheduling interruption in this test only. */
                        struct timespec interval = {.tv_nsec = 30000000};
                        nanosleep(&interval, NULL);
                    }
                }
                /* If capture is late, the previous output has already been
                 * released. Re-check the ring on the next poll. Do not add
                 * a full period to every remaining frame. */
            }
            if (requested_out > done && atomic_load(&m.output->head) > done)
                collect(done++);
        }
        if (read - wrote > peak_depth)
            peak_depth = read - wrote;
        while (wrote < done && snd_write(&tx[wrote])) {
            marks[wrote].submitted = es_now();
            marks[wrote].queued = snd_outstanding();
            wrote++;
        }
        struct timespec nap = {.tv_nsec = 200000};
        nanosleep(&nap, NULL);
    }
    if (graph) {
        atomic_store(&m.ctl->streaming, 0);
        atomic_store(&m.ctl->active_id, 0);
    }
    snd_stop();
    if (stopping)
        return 4;
    finish(n, peak_depth, stalls);
    return 0;
}
