#include "runtime.h"
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <signal.h>
#include <unistd.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <stdarg.h>
#include <string.h>
#include <fcntl.h>

/* The load generators inherit stderr. Emit each short record in one write
 * so an unbuffered character stream cannot interleave multiple processes. */
static void record(const char *format, ...) {
    char line[384];
    va_list args;
    va_start(args, format);
    int len = vsnprintf(line, sizeof line, format, args);
    va_end(args);
    if (len <= 0 || (size_t)len >= sizeof line)
        return;
    ssize_t written;
    do {
        written = write(STDERR_FILENO, line, (size_t)len);
    } while (written < 0 && errno == EINTR);
}
/* Worker-owned telemetry is not authority to signal arbitrary processes.
 * Resolve the running image each time. Never signal a stale replacement. */
static int signal_worker(shared_ctl *c, int small, pid_t pid, int sig) {
    if (pid <= 1 || pid != atomic_load(small ? &c->small_pid : &c->ai_pid)) {
        errno = ESRCH;
        return -1;
    }
    char path[64], name[256] = {0};
    snprintf(path, sizeof(path), "/proc/%d/exefile", pid);
    int file = open(path, O_RDONLY);
    if (file < 0)
        return -1;
    ssize_t n = read(file, name, sizeof(name) - 1);
    close(file);
    const char *base = small ? "earshot-ai-small" : "earshot-ai-big";
    snprintf(path, sizeof(path), "/data/earshot/%s", base);
    if (n <= 0 || strcmp(path, name)) {
        errno = EPERM;
        return -1;
    }
    return kill(pid, sig);
}
int main(int argc, char **argv) {
    if (argc > 1) {
        unsigned mask = argc > 2 ? (unsigned)strtoul(argv[2], 0, 0) : 0;
        es_setup(atoi(argv[1]), mask);
        record("hog_start pid=%d priority=%s mask=0x%x at_ns=%llu\n", getpid(), argv[1], mask,
               (unsigned long long)es_now());
        uint64_t end = es_now() + 5000000000ULL;
        volatile double x = 1;
        while (es_now() < end)
            x = x * 1.00000001 + .00000001;
        record("hog_end pid=%d at_ns=%llu\n", getpid(), (unsigned long long)es_now());
        return x < 0;
    }

    es_setup(10, 0);
    shared_maps m = es_open(0, -1, -1, -1, -1);
    shared_ctl *c = m.ctl;
    int ch = es_channel(&c->chaos_pid, &c->chaos_chid);
    struct _pulse p;
    pid_t stopped = 0;
    uint64_t resume = 0, seq = 0, stop_seq = 0;
    for (;;) {
        uint64_t now = es_now();
        if (stopped && now >= resume) {
            int rc = signal_worker(c, 0, stopped, SIGCONT);
            int err = rc < 0 ? errno : 0;
            now = es_now();
            record("{\"action\":\"resume_ai\",\"serial\":%llu,\"pid\":%d,\"rc\":%d,\"errno\":%d,"
                   "\"at_ns\":%llu}\n",
                   (unsigned long long)stop_seq, stopped, rc, err, (unsigned long long)now);
            atomic_store(&c->resume_ns, now);
            atomic_store(&c->resume_rc, rc);
            atomic_store(&c->stopped_pid, 0);
            atomic_fetch_add(&c->event_serial, 1);
            stopped = 0;
        }
        while (waitpid(-1, 0, WNOHANG) > 0) {
        }
        uint64_t timeout = 100000000;
        if (stopped) {
            now = es_now();
            if (now >= resume)
                continue;
            if (resume - now < timeout)
                timeout = resume - now;
        }
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, 0, &timeout, 0);
        if (MsgReceivePulse(ch, &p, sizeof(p), 0) < 0 || p.code != ES_PULSE_CHAOS)
            continue;
        unsigned encoded = (unsigned)p.value.sival_int;
        int action = encoded & 7;
        unsigned hold_us = encoded >> 3;
        if (!action || (hold_us && (action != 2 || hold_us < 100000 || hold_us > 5000000)))
            continue;
        if (action == 2 && !hold_us)
            hold_us = 2000000;
        int small = action == 7;
        int pid = atomic_load(small ? &c->small_pid : &c->ai_pid);
        int rc = 0, err = 0;
        seq++;
        now = es_now();
        uint64_t requested = now;
        if (action == 1 || action == 2 || action == 7) {
            if (!small && stopped) {
                rc = -1;
                err = EBUSY;
            } else {
                rc = signal_worker(c, small, pid, action == 2 ? SIGSTOP : SIGKILL);
                err = rc < 0 ? errno : 0;
                now = es_now();
                if (action == 2 && !rc) {
                    stopped = pid;
                    stop_seq = seq;
                    atomic_store(&c->stopped_pid, stopped);
                    resume = now + (uint64_t)hold_us * 1000;
                }
            }
        }
        if (action == 3 || action == 6) {
            for (int i = 1; i < 4; i++) {
                pid_t child = fork();
                if (!child) {
                    char mask[16];
                    snprintf(mask, sizeof(mask), "%u", 1u << i);
                    execl("/data/earshot/earshot-chaos", "earshot-chaos", action == 6 ? "22" : "21",
                          mask, NULL);
                    _exit(127);
                }
                if (child < 0) {
                    rc = -1;
                    err = errno;
                }
            }
        }
        if (action == 4)
            atomic_store(&c->loud_until_ns, now + 1000000000ULL);
        if (action == 5)
            atomic_store(&c->inject_until_ns, now + 3000000000ULL);
        record("{\"action\":%d,\"serial\":%llu,\"pid\":%d,\"rc\":%d,\"errno\":%d,\"at_ns\":%llu,"
               "\"requested_ns\":%llu,\"hold_us\":%u,\"silent_blocks\":%llu}\n",
               action, (unsigned long long)seq, pid, rc, err, (unsigned long long)now,
               (unsigned long long)requested, hold_us,
               (unsigned long long)atomic_load(&c->silent_blocks));
        atomic_store(&c->chaos_action, action);
        atomic_store(&c->action_pid, pid);
        atomic_store(&c->action_rc, rc);
        atomic_store(&c->action_ns, now);
        atomic_store(&c->action_serial, seq);
        atomic_fetch_add(&c->event_serial, 1);
    }
}
