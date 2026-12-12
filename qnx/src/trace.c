#include "runtime.h"
#include <stdio.h>
#include <time.h>
/* Observe completed worker records, including results rejected by output. */
static void worker_trace(FILE *f, const audio_ring *ring, const char *name, uint64_t *last) {
    uint64_t head = atomic_load_explicit(&ring->head, memory_order_acquire);
    if (head - *last > ES_RING) {
        fprintf(f,
                "{\"worker\":\"%s\",\"observer_overrun\":true,\"from_id\":%llu,\"to_id\":%llu}\n",
                name, (unsigned long long)*last, (unsigned long long)head);
        *last = head - ES_RING;
    }
    while (*last < head) {
        audio_block b;
        if (!es_get(ring, ++*last, &b))
            continue;
        fprintf(f,
                "{\"worker\":\"%s\",\"id\":%llu,\"seq\":%llu,\"arrival_ns\":%llu,\"step_begin_ns\":"
                "%llu,\"step_end_ns\":%llu,\"ready_ns\":%llu}\n",
                name, (unsigned long long)b.id, (unsigned long long)b.seq,
                (unsigned long long)b.arrival_ns, (unsigned long long)b.step_begin_ns,
                (unsigned long long)b.step_end_ns, (unsigned long long)b.ready_ns);
    }
}
/* Bound device storage even when the host stops collecting. */
static void rotate(FILE **file, const char *path) {
    long size = ftell(*file);
    if (size < 0)
        es_die("trace tell");
    if (size < 24 * 1024 * 1024)
        return;
    char old[540];
    snprintf(old, sizeof(old), "%s.previous", path);
    if (fclose(*file) || rename(path, old) || !(*file = fopen(path, "w")))
        es_die("trace rotation");
}
int main(int argc, char **argv) {
    es_setup(10, 0);
    shared_maps m = es_open(0, -1, 0, -1, 0);
    const char *path = argc > 1 ? argv[1] : "/data/earshot/trace.jsonl";
    char worker_path[512];
    snprintf(worker_path, sizeof(worker_path), "%s.workers.jsonl", path);
    FILE *f = fopen(path, "a"), *workers = fopen(worker_path, "w");
    if (!f || !workers)
        es_die("trace fopen");
    uint64_t id = 0, big = 0, small = 0;
    for (;;) {
        uint64_t head = atomic_load_explicit(&m.trace->head, memory_order_acquire);
        if (head - id > ES_TRACE) {
            atomic_fetch_add(&m.ctl->trace_lost, head - id - ES_TRACE);
            id = head - ES_TRACE;
        }
        while (id < head) {
            trace_block b;
            if (es_trace_get(m.trace, ++id, &b))
                fprintf(f,
                        "{\"session\":%u,\"id\":%llu,\"seq\":%llu,\"arrival_ns\":%llu,\"ai_ready_"
                        "ns\":%llu,\"finish_ns\":%llu,\"ladder\":%d,\"safety\":%d,\"host_repeat\":%"
                        "d,\"ai_candidate\":%d,\"big_status\":%d,\"small_status\":%d,\"big_ready_"
                        "ns\":%llu,\"small_ready_ns\":%llu,\"safety_ready_ns\":%llu,\"peak\":%.9g,"
                        "\"gr_db\":%.5f,\"slack_ms\":%.6f}\n",
                        b.session, (unsigned long long)b.id, (unsigned long long)b.seq,
                        (unsigned long long)b.arrival_ns, (unsigned long long)b.ai_ready_ns,
                        (unsigned long long)b.finish_ns, b.ladder, b.safety, b.host_repeat,
                        b.ai_candidate, b.big_status, b.small_status,
                        (unsigned long long)b.big_ready_ns, (unsigned long long)b.small_ready_ns,
                        (unsigned long long)b.safety_ready_ns, b.peak, b.gr_db, b.slack_ms);
            else
                atomic_fetch_add(&m.ctl->trace_lost, 1);
        }
        worker_trace(workers, m.ai, "BIG", &big);
        worker_trace(workers, m.ai_small, "SMALL", &small);
        fflush(f);
        fflush(workers);
        rotate(&f, path);
        rotate(&workers, worker_path);
        struct timespec t = {0, 50000000};
        nanosleep(&t, 0);
    }
}
