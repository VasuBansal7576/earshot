#include "runtime.h"
#ifndef STUB_PIPELINE
#include "../../core/fit.h"
#endif
#include <sys/mman.h>
#include <sys/neutrino.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sched.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <signal.h>
uint64_t es_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}
void es_die(const char *s) {
    perror(s);
    exit(1);
}
void es_setup(int p, unsigned mask) {
    struct sched_param sp = {.sched_priority = p};
    if (sched_setscheduler(0, SCHED_FIFO, &sp) < 0)
        es_die("FIFO");
    unsigned actual_mask = mask;
    if (mask && ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)mask) < 0) {
        if (mask == 6 && errno == EINVAL) {
            fprintf(stderr,
                    "runmask 0x6 unavailable without startup cluster; temporary core-1 mask 0x2\n");
            actual_mask = 2;
            if (ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)2) < 0)
                es_die("runmask core1");
        } else
            es_die("runmask");
    }
    if (actual_mask) {
        struct {
            int size;
            unsigned runmask, inherit;
        } masks = {1, actual_mask, actual_mask};
        if (ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET_INHERIT, &masks) < 0)
            es_die("inherit runmask");
    }
    if (mlockall(MCL_CURRENT | MCL_FUTURE) < 0)
        es_die("mlockall");
    signal(SIGPIPE, SIG_IGN);
}
void *es_map(const char *n, size_t len, int wr, int create) {
    int fd = shm_open(n, (wr ? O_RDWR : O_RDONLY) | (create ? (O_CREAT | O_EXCL) : 0), 0600);
    if (fd < 0)
        es_die(n);
    if (create && ftruncate(fd, len) < 0)
        es_die("ftruncate");
    void *p = mmap(NULL, len, PROT_READ | (wr ? PROT_WRITE : 0), MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED)
        es_die("mmap");
    if (create)
        memset(p, 0, len);
    if (mlock(p, len) < 0)
        es_die("mlock");
    return p;
}
shared_maps es_open(int create, int iw, int aw, int ow, int tw) {
    shared_maps m = {0};
    m.ctl = es_map("/earshot-ctl", sizeof(*m.ctl), 1, create);
    if (create || iw >= 0)
        m.input = es_map("/earshot-input", sizeof(*m.input), iw > 0 || create, create);
    if (create || aw >= 0) {
        m.ai = es_map("/earshot-ai", sizeof(*m.ai), aw > 0 || create, create);
        m.ai_small = es_map("/earshot-ai-small", sizeof(*m.ai_small), aw > 0 || create, create);
    }
    if (create || ow >= 0)
        m.output = es_map("/earshot-output", sizeof(*m.output), ow > 0 || create, create);
    if (create || tw >= 0)
        m.trace = es_map("/earshot-trace", sizeof(*m.trace), tw > 0 || create, create);
    return m;
}
void es_put(audio_ring *r, const audio_block *b) {
    audio_slot *s = &r->slot[b->id % ES_RING];
    atomic_store_explicit(&s->guard, b->id * 2 + 1, memory_order_seq_cst);
    s->value = *b;
    atomic_store_explicit(&s->guard, b->id * 2, memory_order_release);
    atomic_store_explicit(&r->head, b->id, memory_order_release);
}
int es_get(const audio_ring *r, uint64_t id, audio_block *b) {
    if (!id)
        return 0;
    const audio_slot *s = &r->slot[id % ES_RING];
    if (atomic_load_explicit(&s->guard, memory_order_acquire) != id * 2)
        return 0;
    *b = s->value;
    atomic_thread_fence(memory_order_acquire);
    return atomic_load_explicit(&s->guard, memory_order_acquire) == id * 2;
}
void es_trace_put(trace_ring *r, const trace_block *b) {
    trace_slot *s = &r->slot[b->id % ES_TRACE];
    atomic_store_explicit(&s->guard, b->id * 2 + 1, memory_order_seq_cst);
    s->value = *b;
    atomic_store_explicit(&s->guard, b->id * 2, memory_order_release);
    atomic_store_explicit(&r->head, b->id, memory_order_release);
}
int es_trace_get(const trace_ring *r, uint64_t id, trace_block *b) {
    const trace_slot *s = &r->slot[id % ES_TRACE];
    if (atomic_load_explicit(&s->guard, memory_order_acquire) != id * 2)
        return 0;
    *b = s->value;
    atomic_thread_fence(memory_order_acquire);
    return atomic_load_explicit(&s->guard, memory_order_acquire) == id * 2;
}
int es_channel(_Atomic int *pid, _Atomic int *chid) {
    int c = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (c < 0)
        es_die("ChannelCreate");
    atomic_store(chid, c);
    atomic_store(pid, getpid());
    return c;
}
int es_connect(int pid, int chid) {
    if (pid <= 0 || chid < 0)
        return -1;
    return ConnectAttach(0, pid, chid, _NTO_SIDE_CHANNEL, 0);
}
int es_notify(int *coid, int pid, int chid, int pri, int code, int v) {
    if (*coid < 0)
        *coid = es_connect(pid, chid);
    if (*coid >= 0 && MsgSendPulse(*coid, pri, code, v) < 0) {
        ConnectDetach(*coid);
        *coid = -1;
    }
    return *coid >= 0;
}
void es_nonblock(int f) {
    fcntl(f, F_SETFL, fcntl(f, F_GETFL) | O_NONBLOCK);
    int on = 1;
    setsockopt(f, IPPROTO_TCP, TCP_NODELAY, &on, sizeof(on));
}
int es_listener(int port) {
    int s = socket(AF_INET, SOCK_STREAM, 0), on = 1;
    if (s < 0)
        es_die("socket");
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
    struct sockaddr_in a = {
        .sin_family = AF_INET, .sin_port = htons(port), .sin_addr.s_addr = INADDR_ANY};
    if (bind(s, (void *)&a, sizeof(a)) < 0 || listen(s, 8) < 0)
        es_die("listen");
    es_nonblock(s);
    return s;
}
#ifdef STUB_PIPELINE
#define PIPELINE_NAME "passthrough_stub"
#else
#define PIPELINE_NAME "core_real"
#endif
#ifdef STUB_SAFETY
#define SAFETY_NAME "stub"
#else
#define SAFETY_NAME "core_real"
#endif
#ifdef STUB_AI
#define AI_NAME "stub"
#else
#define AI_NAME "onnxruntime"
#endif
static float db(float x) {
    return x > 1e-12 ? 20 * log10f(x) : -120;
}
void es_stats(shared_ctl *c, char *d, size_t n) {
    char alarm[128] = "null", slacks[512];
    int cls = atomic_load(&c->last_alarm_class);
    const char *labels[] = {"none", "siren", "smoke", "co", "horn", "tone"};
    if (cls >= 1 && cls <= 5)
        snprintf(alarm, sizeof(alarm), "{\"type\":\"%s\",\"t\":%.6f}", labels[cls],
                 atomic_load(&c->last_alarm_unix));
    size_t used = 0;
    unsigned pos = atomic_load(&c->slack_pos), count = pos < 20 ? pos : 20;
    for (unsigned i = 0; i < count; i++) {
        used += snprintf(slacks + used, sizeof(slacks) - used, "%s%.4f", i ? "," : "",
                         atomic_load(&c->slack_history[(pos - count + i) % 20]));
    }
    slacks[used] = 0;
    snprintf(d, n,
             "{\"t\":\"stats\",\"src\":\"%s\",\"engine\":\"%s\",\"pipeline\":\"%s\",\"safety_"
             "engine\":\"%s\",\"in_dbfs\":%.3f,\"out_dbfs\":%.3f,\"gr_db\":%.3f,\"peak_dbfs\":%.3f,"
             "\"ceiling_dbfs\":%.1f,\"silent_blocks\":%llu,\"alarms\":%llu,\"last_alarm\":%s,"
             "\"safety\":%s,\"slack_ms\":[%s],\"miss_ai\":%llu,\"miss_host\":%llu,\"clamped\":%llu,"
             "\"preset\":\"%s\",\"g_voice_db\":%.1f,\"g_rest_db\":%.1f,\"profile\":\"%s\","
             "\"empathy\":\"%s\",\"blocks\":%llu,\"restarts\":%llu,\"ai_pid\":%d,\"ai_ready_pid\":%"
             "d,\"small_pid\":%d,\"small_ready_pid\":%d,\"small_restarts\":%llu,\"tx_drops\":%llu,"
             "\"trace_lost\":%llu,\"late_ticks\":%llu}",
             atomic_load(&c->ladder) == 2   ? "BIG"
             : atomic_load(&c->ladder) == 1 ? "SMALL"
                                            : "RAW",
             AI_NAME, PIPELINE_NAME, SAFETY_NAME, db(atomic_load(&c->input_rms)),
             db(atomic_load(&c->output_rms)), atomic_load(&c->gr_db), db(atomic_load(&c->peak)),
             c->cfg.ceiling_dbfs, (unsigned long long)atomic_load(&c->silent_blocks),
             (unsigned long long)atomic_load(&c->alarms), alarm,
             atomic_load(&c->safety_class) ? "true" : "false", slacks,
             (unsigned long long)atomic_load(&c->ai_misses),
             (unsigned long long)atomic_load(&c->host_underruns),
             (unsigned long long)atomic_load(&c->clamped), c->preset, c->cfg.speech_db,
             c->cfg.rest_db, c->cfg.fit_profile, c->empathy,
             (unsigned long long)atomic_load(&c->output_blocks),
             (unsigned long long)atomic_load(&c->restarts), atomic_load(&c->ai_pid),
             atomic_load(&c->ai_ready_pid), atomic_load(&c->small_pid),
             atomic_load(&c->small_ready_pid), (unsigned long long)atomic_load(&c->small_restarts),
             (unsigned long long)atomic_load(&c->tx_drops),
             (unsigned long long)atomic_load(&c->trace_lost),
             (unsigned long long)atomic_load(&c->late_ticks));
    size_t offset = strlen(d);
    if (offset == 0 || offset >= n - 1)
        return;
    --offset;
#define APPEND(...)                                                                                \
    do {                                                                                           \
        int k = snprintf(d + offset, n - offset, __VA_ARGS__);                                     \
        if (k < 0 || (size_t)k >= n - offset)                                                      \
            return;                                                                                \
        offset += k;                                                                               \
    } while (0)
    APPEND(",\"tracks\":%d,\"tracks_active\":%d,\"horn\":%d,\"gains\":[",
           atomic_load(&c->multitrack), atomic_load(&c->multi_active), atomic_load(&c->horn));
    for (int i = 0; i < 20; i++)
        APPEND("%s%.1f", i ? "," : "", i == 17 ? c->cfg.speech_db : atomic_load(&c->gains[i]));
    APPEND("],\"levels\":[");
    for (int i = 0; i < 20; i++)
        APPEND("%s%.1f", i ? "," : "", db(atomic_load(&c->levels[i])));
    APPEND("],\"meter_mask\":%u,\"meter\":[", atomic_load(&c->meter_mask));
    for (int i = 0; i < 20; i++)
        APPEND("%s%.1f", i ? "," : "", db(atomic_load(&c->meter[i])));
    APPEND("],\"bands\":[");
    for (int i = 0; i < 12; i++)
        APPEND("%s%d", i ? "," : "", c->bands[i]);
    APPEND("],\"focused\":%d,\"streaming\":%d,\"high_res_timer\":%d", atomic_load(&c->focused),
           atomic_load(&c->streaming), atomic_load(&c->high_res_timer));
    APPEND(",\"blocked_ticks\":%llu", (unsigned long long)atomic_load(&c->blocked_ticks));
    APPEND(",\"source_sessions\":%llu,\"source_blocks\":%llu,\"host_repeats\":%llu",
           (unsigned long long)atomic_load(&c->source_sessions),
           (unsigned long long)atomic_load(&c->source_blocks),
           (unsigned long long)atomic_load(&c->host_repeats));
    APPEND(",\"protected_blocks\":%llu,\"safety_missing\":%llu,\"invalid_input\":%llu",
           (unsigned long long)atomic_load(&c->protected_blocks),
           (unsigned long long)atomic_load(&c->safety_missing),
           (unsigned long long)atomic_load(&c->invalid_input));
    APPEND(",\"action_serial\":%llu,\"action\":%d,\"action_pid\":%d,\"action_rc\":%d,\"action_ns\":"
           "%llu",
           (unsigned long long)atomic_load(&c->action_serial), atomic_load(&c->chaos_action),
           atomic_load(&c->action_pid), atomic_load(&c->action_rc),
           (unsigned long long)atomic_load(&c->action_ns));
    APPEND(",\"stopped_pid\":%d,\"resume_ns\":%llu,\"resume_rc\":%d", atomic_load(&c->stopped_pid),
           (unsigned long long)atomic_load(&c->resume_ns), atomic_load(&c->resume_rc));
    APPEND(",\"intervals_over_12ms\":%llu,\"worst_interval_ms\":%.6f}",
           (unsigned long long)atomic_load(&c->missed_intervals),
           atomic_load(&c->worst_interval_ns) / 1e6);
#undef APPEND
}
int es_command(shared_ctl *c, const char *kind, const char *v) {
    if (!strcmp(kind, "chaos")) {
        const char *names[] = {"kill_ai",      "hang_ai",   "cpu_storm", "loud_attack",
                               "inject_siren", "starve_ai", "kill_small"};
        int action = 0;
        unsigned hold_us = 0;
        for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); i++)
            if (!strcmp(v, names[i]))
                action = (int)i + 1;
        if (!strncmp(v, "hang_ai ", 8)) {
            char *end;
            unsigned long value = strtoul(v + 8, &end, 10);
            if (*end || value < 100000 || value > 5000000)
                return EINVAL;
            hold_us = (unsigned)value;
            action = 2;
        }
        if (!action)
            return EINVAL;
        int co = es_connect(atomic_load(&c->chaos_pid), atomic_load(&c->chaos_chid));
        if (co < 0)
            return EAGAIN;
        int rc = MsgSendPulse(co, 10, ES_PULSE_CHAOS, (int)(hold_us << 3) | action);
        int error = rc < 0 ? errno : 0;
        ConnectDetach(co);
        return error;
    }
    if (!strcmp(kind, "horn")) {
        if (strcmp(v, "on") && strcmp(v, "off"))
            return EINVAL;
        atomic_store(&c->horn, !strcmp(v, "on"));
        return 0;
    }
    if (!strcmp(kind, "tracks")) {
        if (!strcmp(v, "on") || !strcmp(v, "off")) {
            atomic_store(&c->multitrack, !strcmp(v, "on"));
            return 0;
        }
        int i;
        float gain;
        char tail;
        if (sscanf(v, "%d %f %c", &i, &gain, &tail) != 2 || i < 0 || i >= 20 || !isfinite(gain) ||
            gain < -60 || gain > 12)
            return EINVAL;
        atomic_fetch_add(&c->cfg_version, 1);
        if (i == 17)
            c->cfg.speech_db = gain;
        atomic_store(&c->gains[i], gain);
        strcpy(c->preset, "custom");
        atomic_fetch_add(&c->cfg_version, 1);
        return 0;
    }
#ifndef STUB_PIPELINE
    if (!strcmp(kind, "fit") && !strncmp(v, "personal ", 9)) {
        double hl[12];
        char *end;
        const char *cur = v + 9;
        for (int i = 0; i < 12; i++) {
            long x = strtol(cur, &end, 10);
            if (cur == end || x < 0 || x > 45)
                return EINVAL;
            hl[i] = x;
            cur = end;
        }
        if (*cur)
            return EINVAL;
        Fit design;
        if (fit_init(&design, hl, hl + 6))
            return EINVAL;
        atomic_fetch_add(&c->cfg_version, 1);
        for (int i = 0; i < 12; i++)
            c->bands[i] = (int)hl[i];
        memcpy(c->custom_taps, design.taps, sizeof(design.taps));
        strcpy(c->cfg.fit_profile, "personal");
        atomic_fetch_add(&c->cfg_version, 1);
        return 0;
    }
#endif
    if (!strcmp(kind, "mix")) {
        float s = c->cfg.speech_db, r = c->cfg.rest_db;
        int found = sscanf(v, "speech=%f rest=%f", &s, &r);
        if (found < 1)
            return EINVAL;
        if (!isfinite(s) || !isfinite(r) || s < -60 || s > 12 || r < -60 || r > 12)
            return EINVAL;
        atomic_fetch_add(&c->cfg_version, 1);
        c->cfg.speech_db = s;
        if (c->cfg.rest_db != r)
            for (int j = 0; j < 20; j++)
                atomic_store(&c->gains[j], r);
        atomic_store(&c->track_rest, r);
        c->cfg.rest_db = r;
        strcpy(c->preset, "custom");
        atomic_fetch_add(&c->cfg_version, 1);
        return 0;
    }
    if (!strcmp(kind, "preset")) {
        const char *names[] = {"cafe", "street", "focus", "home", "raw", "nature"};
        float s[] = {6, 3, 8, 4, 0, -6}, r[] = {-20, -24, -60, -6, 0, -10};
        for (int i = 0; i < 6; i++)
            if (!strcmp(v, names[i])) {
                atomic_fetch_add(&c->cfg_version, 1);
                c->cfg.speech_db = s[i];
                c->cfg.rest_db = r[i];
                atomic_store(&c->track_rest, r[i]);
                for (int j = 0; j < 20; j++)
                    atomic_store(&c->gains[j], r[i]);
                if (i == 5) {
                    atomic_store(&c->multitrack, 1);
                    int nature[] = {2, 7, 14, 18};
                    for (int k = 0; k < 4; k++)
                        atomic_store(&c->gains[nature[k]], 4);
                }
                strcpy(c->preset, names[i]);
                atomic_fetch_add(&c->cfg_version, 1);
                return 0;
            }
        return EINVAL;
    }
    if (!strcmp(kind, "fit")) {
        if (strcmp(v, "normal") && strcmp(v, "mild") && strcmp(v, "moderate") &&
            strcmp(v, "sloping") && strcmp(v, "ref_mild") && strcmp(v, "ref_moderate") &&
            strcmp(v, "ref_sloping"))
            return EINVAL;
        atomic_fetch_add(&c->cfg_version, 1);
        snprintf(c->cfg.fit_profile, 16, "%s", v);
        atomic_fetch_add(&c->cfg_version, 1);
        return 0;
    }
    if (!strcmp(kind, "empathy")) {
        if (strcmp(v, "normal") && strcmp(v, "loss") && strcmp(v, "loss_earshot"))
            return EINVAL;
        snprintf(c->empathy, 16, "%s", v);
        return 0;
    }
    return EINVAL;
}
