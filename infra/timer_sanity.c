/* Internal 60-second, 6 ms SCHED_FIFO wake-up sanity check. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#define PERIOD_NS INT64_C(6000000)
#define SAMPLES 10000

static int64_t ns(struct timespec t) {
    return (int64_t)t.tv_sec * INT64_C(1000000000) + t.tv_nsec;
}

static int failed;

static void *measure(void *unused) {
    (void)unused;
    struct timespec start, now, resolution;
    struct sched_param param;
    int policy;
    int rc = pthread_getschedparam(pthread_self(), &policy, &param);
    if (rc || policy != SCHED_FIFO) {
        fprintf(stderr, "SCHED_FIFO verification failed: %s\n", rc ? strerror(rc) : "wrong policy");
        failed = 1;
        return NULL;
    }
    if (clock_getres(CLOCK_MONOTONIC, &resolution) || clock_gettime(CLOCK_MONOTONIC, &start)) {
        perror("clock query");
        failed = 1;
        return NULL;
    }
    unsigned late = 0, over_period = 0, early = 0;
    int64_t sum = 0, max = 0;
    for (int i = 1; i <= SAMPLES; ++i) {
        int64_t due = ns(start) + i * PERIOD_NS;
        struct timespec deadline = { .tv_sec = due / INT64_C(1000000000),
                                     .tv_nsec = due % INT64_C(1000000000) };
        do { rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL); } while (rc == EINTR);
        if (rc) {
            fprintf(stderr, "clock_nanosleep: %s\n", strerror(rc));
            failed = 1;
            return NULL;
        }
        if (clock_gettime(CLOCK_MONOTONIC, &now)) {
            perror("clock_gettime");
            failed = 1;
            return NULL;
        }
        int64_t lateness = ns(now) - due;
        late += lateness > INT64_C(1000000);
        over_period += lateness > PERIOD_NS;
        early += lateness < 0;
        sum += lateness;
        if (lateness > max) max = lateness;
    }
    printf("policy=SCHED_FIFO priority=%d clock=CLOCK_MONOTONIC resolution_ns=%" PRId64 "\n", param.sched_priority, ns(resolution));
    printf("period_ns=%" PRId64 " samples=%d elapsed_ns=%" PRId64 "\n", PERIOD_NS, SAMPLES, ns(now) - ns(start));
    printf("late_gt_1ms=%u late_gt_6ms=%u early=%u max_lateness_ns=%" PRId64 " mean_lateness_ns=%" PRId64 "\n", late, over_period, early, max, sum / SAMPLES);
    return NULL;
}

int main(void) {
    pthread_attr_t attr;
    pthread_t thread;
    struct sched_param param = { .sched_priority = 20 };
    int rc = pthread_attr_init(&attr);
    if (!rc) rc = pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    if (!rc) rc = pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    if (!rc) rc = pthread_attr_setschedparam(&attr, &param);
    if (!rc) rc = pthread_create(&thread, &attr, measure, NULL);
    if (rc) { fprintf(stderr, "SCHED_FIFO thread creation: %s\n", strerror(rc)); return 1; }
    pthread_attr_destroy(&attr);
    rc = pthread_join(thread, NULL);
    if (rc) { fprintf(stderr, "pthread_join: %s\n", strerror(rc)); return 1; }
    return failed;
}
