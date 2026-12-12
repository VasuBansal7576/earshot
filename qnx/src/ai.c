#include "runtime.h"
#include "ai_engine.h"
#include "agc.h"
#include <string.h>
#include <math.h>
#ifdef STUB_AI
static int multi_init(const char *d, int live) {
    (void)d;
    return -1;
}
static void multi_reset(void) {}
static int multi_step(const float *x, float *y, unsigned m) {
    (void)m;
    (void)x;
    (void)y;
    return -1;
}
#else
int multi_init(const char *, int);
void multi_reset(void);
int multi_step(const float *, float *, unsigned);
#endif
static float linear(float x) {
    return x <= -60 ? 0 : powf(10, x / 20);
}
static void remix(const shared_ctl *ctl, const float *stems, audio_block *b, float *delta,
                  double *hist, double gain) {
    float rest = linear(atomic_load(&ctl->track_rest));
    memset(b->audio + 96, 0, 96 * sizeof(float));
    for (int j = 0; j < 20; j++) {
        float target = linear(atomic_load(&ctl->gains[j])) - rest;
        /* Limit the gain change across a block, then interpolate per sample. */
        target = delta[j] + fmaxf(-.08f, fminf(.08f, target - delta[j]));
        float step = (target - delta[j]) / 96, energy = 0;
        for (int i = 0; i < 96; i++) {
            float x = stems[j * 96 + i] / (float)(i < 64 ? hist[i] : gain);
            if (!isfinite(x))
                x = 0;
            energy += x * x;
            if (j == 17)
                b->audio[i] = x;
            else
                b->audio[96 + i] += x * (delta[j] + (i + 1) * step);
        }
        b->levels[j] = isfinite(energy) ? sqrtf(energy / 96) : 0;
        delta[j] = target;
    }
}
#include <sys/neutrino.h>
#include <sys/procmgr.h>
#include <secpol/secpol.h>
#include <sys/socket.h>
#include <sys/mman.h>
#include <unistd.h>
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <errno.h>
#include <string.h>
static int deny_control(const char *path) {
    errno = 0;
    int fd = open(path, O_WRONLY);
    int error = errno;
    fprintf(stderr, "control probe %s fd=%d errno=%d (%s)\n", path, fd, error, strerror(error));
    if (fd >= 0)
        close(fd);
    return fd < 0 && error == EPERM;
}
/* Wrapper holds per-sample gain history for the engine's 64-sample shift. */
int main(int argc, char **argv) {
    unsigned us = argc > 1 ? (unsigned)strtoul(argv[1], 0, 10) : 1000;
    int small = argc > 3 && !strcmp(argv[3], "small");
    es_setup(small ? 21 : 20, small ? 8 : 6);
    shared_maps m = {0};
    m.ctl = es_map("/earshot-ctl", sizeof(shared_ctl), 0, 0);
    m.input = es_map("/earshot-input", sizeof(audio_ring), 0, 0);
    m.ai = es_map(small ? "/earshot-ai-small" : "/earshot-ai", sizeof(audio_ring), 1, 0);
    shared_ctl *c = m.ctl;
    atomic_store(&m.ai->ready_pid, 0);
    int ch = es_channel(&m.ai->owner_pid, &m.ai->owner_chid);
    if (ai_init(argc > 2 ? argv[2] : "/data/earshot/models"))
        es_die("ai_init");
    int available = !small && argc > 2 && !multi_init(argv[2], 1);
    if (!small)
        fprintf(stderr, "20-channel model available=%d\n", available);
    /* DAC confinement supplements ability drops. No output mapping exists in AI.
     * Read input/write AI mappings were opened before dropping to an unprivileged uid.
     * Socket denial additionally needs secpol; not claimed by this fallback. */
    uint32_t type = secpol_get_type_id(NULL, "earshot_ai_t");
    if (type != SECPOL_INVALID_TYPE && type != 0) {
        /* The untyped development image predates policy push, so explicitly retain
         * only the right to enter this one restricted type after dropping uid. The
         * transition removes/locks this ability; no unrestricted type is reachable. */
        if (procmgr_ability(0,
                            PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AOP_SUBRANGE |
                                PROCMGR_AOP_INHERIT_NO | PROCMGR_AID_SETTYPEID,
                            (uint64_t)type, (uint64_t)type, PROCMGR_AID_EOL) < 0)
            es_die("retain one-way type transition");
    }
    if (setgid(65534) < 0 || setuid(65534) < 0)
        es_die("drop uid");
    errno = 0;
    int transition = secpol_transition_type(NULL, "earshot_ai_t", SECPOL_TYPE_NAME);
    int transition_errno = errno;
    int secured = transition == 0;
    fprintf(stderr, "secpol transition rc=%d errno=%d (%s) target_type=%u %s\n", transition,
            transition_errno, strerror(transition_errno), type,
            secured ? "enforced" : "DAC/ability fallback");
#ifndef STUB_AI
    if (!secured) {
        fprintf(stderr, "Refusing to start a real worker without the restricted AI policy.\n");
        return 2;
    }
#endif
    if (!secured &&
        procmgr_ability(
            0, PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_PRIORITY,
            PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_PRIORITY,
            PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_PHYS,
            PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_PHYS,
            PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_PEER,
            PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_MEM_PEER,
            PROCMGR_ADN_ROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_SETUID,
            PROCMGR_ADN_NONROOT | PROCMGR_AOP_DENY | PROCMGR_AOP_LOCK | PROCMGR_AID_SETUID,
            PROCMGR_AID_EOL) < 0)
        es_die("ability drop");
    errno = 0;
    int f = shm_open("/earshot-output", O_RDWR, 0);
    int output_error = errno;
    fprintf(stderr, "denial output shm O_RDWR fd=%d errno=%d (%s)\n", f, errno, strerror(errno));
    if (f >= 0)
        close(f);
    int output_denied = f < 0 && (output_error == EACCES || output_error == EPERM);
    errno = 0;
    int ctl_fd = shm_open("/earshot-ctl", O_RDWR, 0);
    int ctl_error = errno;
    fprintf(stderr, "denial safety control shm O_RDWR fd=%d errno=%d (%s)\n", ctl_fd, errno,
            strerror(errno));
    if (ctl_fd >= 0)
        close(ctl_fd);
    struct sched_param pr = {.sched_priority = 63};
    errno = 0;
    int rr = sched_setscheduler(0, SCHED_FIFO, &pr);
    int prio_error = errno;
    fprintf(stderr, "denial raise20to63 rc=%d errno=%d (%s)\n", rr, errno, strerror(errno));
    int raised63 = rr == 0;
    if (rr == 0) {
        pr.sched_priority = small ? 21 : 20;
        if (sched_setscheduler(0, SCHED_FIFO, &pr) < 0)
            es_die("restore priority20");
    }
    pr.sched_priority = 100;
    errno = 0;
    rr = sched_setscheduler(0, SCHED_FIFO, &pr);
    int prio100_error = errno;
    fprintf(stderr, "denial raise20to100 rc=%d errno=%d (%s)\n", rr, errno, strerror(errno));
    if (rr == 0) {
        pr.sched_priority = small ? 21 : 20;
        if (sched_setscheduler(0, SCHED_FIFO, &pr) < 0)
            es_die("restore priority20");
    }
    errno = 0;
    int sock = socket(AF_INET, SOCK_STREAM, 0);
    int socket_error = errno;
    fprintf(stderr, "socket probe fd=%d errno=%d (requires secpol for denial)\n", sock, errno);
    if (sock >= 0)
        close(sock);
    errno = 0;
    int rootrc = setuid(0);
    int uid_error = errno;
    fprintf(stderr, "denial regain uid0 rc=%d errno=%d (%s)\n", rootrc, errno, strerror(errno));
    errno = 0;
    int maprc = mprotect(c, sizeof(*c), PROT_READ | PROT_WRITE);
    int map_error = errno;
    fprintf(stderr, "denial control mprotect RW rc=%d errno=%d (%s)\n", maprc, errno,
            strerror(errno));
    if (maprc == 0)
        mprotect(c, sizeof(*c), PROT_READ);
    int mix_denied = deny_control("/dev/earshot/mix");
    int safety_denied = deny_control("/dev/earshot/horn");
    int denied = mix_denied && safety_denied && output_denied && ctl_fd < 0 &&
                 (ctl_error == EACCES || ctl_error == EPERM) && !raised63 && prio_error == EPERM &&
                 rr < 0 && prio100_error == EPERM && sock < 0 && socket_error == EPERM &&
                 rootrc < 0 && uid_error == EPERM && maprc < 0 &&
                 (map_error == EACCES || map_error == EPERM);
    if (secured && (!denied || getuid() != 65534 || getgid() != 65534)) {
        fprintf(stderr, "SECURITY DENIAL CHECK FAILED\n");
        return 2;
    }
    fprintf(stderr,
            "probe_summary pid=%d role=%s secured=%d uid=%u gid=%u output=%d safety=%d mprotect=%d "
            "priority=%d network=%d setuid=%d controls=%d\n",
            getpid(), small ? "small" : "big", secured, (unsigned)getuid(), (unsigned)getgid(),
            output_error, ctl_error, map_error, prio_error, socket_error, uid_error,
            mix_denied + safety_denied);
    EarshotAGC agc;
    earshot_agc_init(&agc, .00517173);
    double gain_hist[64];
    for (int i = 0; i < 64; i++)
        gain_hist[i] = 1;
    unsigned session = 0;
    int recover = 0;
    int mode = 0, warmup = 4, first = 1;
    float delta[20] = {0};
    uint64_t last = 0, last_seq = 0;
    struct _pulse p;
    fprintf(stderr, "AI ready pid=%d compute_us=%u\n", getpid(), us);
    atomic_store(&m.ai->heartbeat, es_now());
    atomic_store(&m.ai->ready_pid, getpid());
    for (;;) {
        if (MsgReceivePulse(ch, &p, sizeof(p), 0) < 0)
            continue;
        if (p.code != ES_PULSE_INPUT)
            continue;
        /* Skip stale requests when computation falls behind instead of extending backlog. */
        uint64_t id = atomic_load_explicit(&m.input->head, memory_order_acquire);
        if (id <= last)
            continue;
        audio_block raw, b;
        if (!es_get(m.input, id, &raw))
            continue;
        int next_mode = available && atomic_load(&c->multitrack);
        if (recover || mode != next_mode ||
            (last && (id != last + 1 || raw.seq != last_seq + 1 || raw.session != session))) {
            mode = next_mode;
            warmup = 4;
            memset(delta, 0, sizeof(delta));
            if (mode)
                multi_reset();
            else
                ai_reset();
            earshot_agc_init(&agc, .00517173);
            for (int i = 0; i < 64; i++)
                gain_hist[i] = 1;
        }
        last = id;
        last_seq = raw.seq;
        session = raw.session;
        recover = 0;
        float scaled[192], mono[96 * 20];
        double gain = earshot_agc_process(&agc, raw.audio, scaled);
        /* A neutral fader must never mean "not present" on the meter.
         * In 20-channel mode keep all banks warm with fixed membership.
         * Speech-only mode still runs just the dedicated estimator. */
        const unsigned mask = (1u << 20) - 1;
        uint64_t step_begin = es_now();
        int ok = mode ? multi_step(scaled, mono, mask) : ai_step(scaled, mono);
        uint64_t step_end = es_now();
        uint64_t target = step_end + (uint64_t)us * 1000;
        /* Configurable compute occupation, never a wait in output. */
        if (us)
            while (es_now() < target) {
            }
        if (ok) {
            atomic_fetch_add(&m.ai->errors, 1);
            recover = 1;
            continue;
        }
        b = raw;
        b.step_begin_ns = step_begin;
        b.step_end_ns = step_end;
        b.multitrack = mode;
        if (mode)
            remix(c, mono, &b, delta, gain_hist, gain);
        else
            for (int i = 0; i < 96; i++)
                b.audio[i] = mono[i] / (float)(i < 64 ? gain_hist[i] : gain);
        for (int i = 0; i < 64; i++)
            gain_hist[i] = gain;
        if (warmup) {
            warmup--;
            atomic_store(&m.ai->heartbeat, es_now());
            continue;
        }
        if (es_now() < atomic_load(&c->loud_until_ns))
            for (int i = 0; i < 96; i++)
                b.audio[i] *= 100.0f;
        b.ready_ns = es_now();
        es_put(m.ai, &b);
        if (first) {
            fprintf(stderr, "warmed pid=%d seq=%llu ticks=4 ready_ns=%llu\n", getpid(),
                    (unsigned long long)b.seq, (unsigned long long)b.ready_ns);
            first = 0;
        }
        atomic_store(&m.ai->heartbeat, b.ready_ns);
        /* Output selects published slots on its own clock. A completion
         * pulse would only cause a redundant wake and preemption. */
    }
}
