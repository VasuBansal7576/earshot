#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include "safety.h"
#include "adapter.h"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#ifdef __APPLE__
#include <pthread/qos.h>
#endif
static uint64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000 + (uint64_t)t.tv_nsec;
}
static int compare(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x > y ? 1 : (x < y ? -1 : 0);
}
int main(void) {
#ifdef __APPLE__
    if (pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0)) return 1;
#endif
    const int n = 1000000;
    uint64_t *ns = malloc((size_t)n * sizeof(*ns));
    if (!ns)
        return 1;
    safety_init();
    static float samples[4][1024][ES_SAMPLES];
    uint32_t rng = 5;
    double phase = 0;
    for (int b = 0; b < 1024; b++)
        for (int i = 0; i < ES_FRAMES; i++) {
            rng = 1664525 * rng + 1013904223;
            double noise = (rng / 4294967296.0) * 2 - 1;
            double t = (b * 96 + i) / 16000.0, u = fmod(t, 4), v = fmod(t, 5.8);
            phase += 2 * ES_PI * (1000 + 400 * sin(2 * ES_PI * 2.8 * t)) / 16000;
            int smoke = u < .5 || (u >= 1 && u < 1.5) || (u >= 2 && u < 2.5),
                co = v < .7 && fmod(v, .2) < .1;
            for (int e = 0; e < 2; e++) {
                samples[0][b][2 * i + e] = (float)(b < 128 ? 0 : noise);
                samples[1][b][2 * i + e] = (float)(.2 * sin(phase));
                samples[2][b][2 * i + e] = (float)(smoke * .2 * sin(2 * ES_PI * 3100 * t));
                samples[3][b][2 * i + e] = (float)(co * .2 * sin(2 * ES_PI * 3100 * t));
            }
        }
    samples[0][1023][1] = NAN;
    uint64_t start = now(), max = 0;
    unsigned misses = 0;
    uint64_t max_cpu=0;
    struct timespec cpu_start,cpu_end;
    volatile unsigned hits = 0;
    for (int b = 0; b < n; b++) {
        if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&cpu_start))return 1;
        uint64_t a = now();
        int active = safety_process(samples[(b / 1024) % 4][b % 1024]);
        uint64_t dt = now() - a;
        if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&cpu_end))return 1;
        uint64_t cpu=(cpu_end.tv_sec-cpu_start.tv_sec)*1000000000LL+cpu_end.tv_nsec-cpu_start.tv_nsec;
        if(cpu>max_cpu)max_cpu=cpu;
        ns[b] = dt;
        if (dt > max)
            max = dt;
        if (dt > 6000000)
            misses++;
        hits += active != 0;
    }
    uint64_t elapsed = now() - start;
    FILE *raw = fopen("core/out/deployed_bench_ns.bin", "wb");
    if (!raw) {
        free(ns);
        return 1;
    }
    fwrite(ns, sizeof(*ns), (size_t)n, raw);
    fclose(raw);
    qsort(ns, (size_t)n, sizeof(*ns), compare);
    printf("safety timing M4 blocks=%d p50_us=%.3f p99_us=%.3f worst_observed_us=%.3f over_6ms=%u "
           "elapsed_s=%.3f hits=%u\n",
           n, ns[n / 2] / 1000.0, ns[n * 99 / 100] / 1000.0, max / 1000.0, misses, elapsed / 1e9,
           hits);
    FILE *f = fopen("docs/evidence/revision/safety_timing.json", "w");
    if (!f) {
        free(ns);
        return 1;
    }
    fprintf(f,
            "{\"blocks\":%d,\"p50_us\":%.3f,\"p99_us\":%.3f,\"worst_observed_us\":%.3f,\"over_"
            "6ms\":%u,\"elapsed_s\":%.3f,\"max_cpu_us\":%.3f}\n",
            n, ns[n / 2] / 1000.0, ns[n * 99 / 100] / 1000.0, max / 1000.0, misses, elapsed / 1e9, max_cpu / 1000.0);
    fclose(f);
    free(ns);
    return 0;
}
