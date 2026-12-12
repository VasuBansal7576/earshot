/* SPDX-License-Identifier: GPL-2.0-or-later
 * Optional measurements in a private copy of QEMU. vCPU 0 is the sole
 * writer. The owner reads the file only after the entire VM has exited. */
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <mach/mach_time.h>

enum es_phase {
    ES_OTHER,
    ES_TIMER,
    ES_WAKE_LOCK,
    ES_HVF,
    ES_EXIT_LOCK,
    ES_PHASES
};
enum { ES_CAPACITY = 131072 };

typedef struct EsSpan {
    uint64_t start, end, phase, requested_ns;
} EsSpan;
typedef struct EsLog {
    uint64_t version, capacity, stored, errors;
    uint64_t numer, denom, offset, floor;
    uint64_t first, last;
    uint64_t count[ES_PHASES], total[ES_PHASES];
    EsSpan records[ES_CAPACITY];
} EsLog;

static EsLog *es_create(const char *path)
{
    mach_timebase_info_data_t base;
    EsLog *log;
    int fd;

    if (!path || !*path) {
        return NULL;
    }
    if (*path != '/' || mach_timebase_info(&base) != KERN_SUCCESS ||
        !base.numer || !base.denom) {
        fprintf(stderr, "Earshot clock unavailable\n");
        return NULL;
    }
    fd = open(path, O_CREAT | O_EXCL | O_NOFOLLOW | O_RDWR | O_CLOEXEC, 0600);
    if (fd < 0) {
        perror("Earshot private clock log");
        return NULL;
    }
    if (ftruncate(fd, sizeof(*log)) != 0) {
        perror("Earshot clock log size");
        close(fd);
        return NULL;
    }
    log = mmap(NULL, sizeof(*log), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (log == MAP_FAILED) {
        perror("Earshot clock log mapping");
        return NULL;
    }
    memset(log, 0, sizeof(*log));
    log->version = 1;
    log->capacity = ES_CAPACITY;
    log->numer = base.numer;
    log->denom = base.denom;
    log->floor = (2000000ULL * base.denom + base.numer - 1) / base.numer;
    log->offset = hvf_state->vtimer_offset;
    log->first = log->last = hvf_vtimer_val_raw();
    return log;
}

static void es_region(CPUState *cpu, enum es_phase next, uint64_t wanted)
{
    static bool checked;
    static EsLog *log;
    static enum es_phase phase;
    static uint64_t requested;
    uint64_t stamp, elapsed;

    if (cpu->cpu_index != 0) {
        return;
    }
    if (!checked) {
        checked = true;
        log = es_create(getenv("EARSHOT_VIRTUAL_CLOCK"));
    }
    if (!log) {
        return;
    }
    stamp = hvf_vtimer_val_raw();
    if (stamp < log->last || log->offset != hvf_state->vtimer_offset) {
        log->errors++;
        return;
    }
    elapsed = stamp - log->last;
    log->count[phase]++;
    log->total[phase] += elapsed;
    if (elapsed >= log->floor) {
        if (log->stored < log->capacity) {
            log->records[log->stored++] = (EsSpan) {
                log->last, stamp, phase, requested
            };
        } else {
            log->errors++;
        }
    }
    log->last = stamp;
    phase = next;
    requested = wanted;
}
