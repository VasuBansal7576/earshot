/* QNX 8 aarch64le, QEMU virtio-mmio, four split queues, one device owner.
 * Wire structures follow OASIS Virtio 1.2 sections 2.7, 4.2 and 5.14.
 * Only S16LE stereo at 16 kHz. The CPU and this VM's DMA are coherent.
 * The caller drives all queue operations from one thread. */
#include "virtio_snd.h"
#include <inttypes.h>
#include <stddef.h>
#include <stdalign.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#if !defined(__aarch64__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "Only the AArch64 little-endian QEMU test profile is supported"
#endif

enum {
    /* Fourth virtio-mmio slot on the audio test machine. */
    BASE = 0x0a003800,
    PAGE = 4096,
    MAGIC = 0x00,
    VERSION = 0x04,
    DEVICE = 0x08,
    VENDOR = 0x0c,
    OFFERED = 0x10,
    OFFERED_PAGE = 0x14,
    ACCEPT = 0x20,
    ACCEPT_PAGE = 0x24,
    GUEST_PAGE = 0x28,
    SELECT_QUEUE = 0x30,
    CAPACITY = 0x34,
    ENTRIES = 0x38,
    ALIGNMENT = 0x3c,
    FRAME_NUM = 0x40,
    READY = 0x44,
    NOTIFY = 0x50,
    INTERRUPT = 0x60,
    ACK = 0x64,
    STATUS = 0x70,
    TABLE_ADDR = 0x80,
    DRIVER_ADDR = 0x90,
    DEVICE_ADDR = 0xa0,
    STREAMS = 0x104,
};
enum { CONTROL = 0, EVENT = 1, TX = 2, RX = 3, QUEUES = 4, N = 32, NEXT = 1, WRITE = 2 };
enum {
    INFO = 0x100,
    PARAMS,
    PREPARE,
    RELEASE,
    START,
    STOP,
    SUCCESS = 0x8000,
    XRUN = 0x1101,
    PCM_16 = 5,
    RATE_16K = 3
};

typedef struct {
    uint64_t address;
    uint32_t size;
    uint16_t flags, next;
} desc;
typedef struct {
    uint32_t id, length;
} result;
typedef struct {
    desc chain[N];
    struct {
        uint16_t flags, idx, head[N], event;
    } driver;
    alignas(PAGE) struct {
        uint16_t flags, idx;
        result item[N];
        uint16_t event;
    } used;
} split_ring;
typedef struct {
    uint32_t request, stream, buffer_bytes, period_bytes, flags;
    uint8_t channels, format, rate, reserved;
} params;
typedef struct {
    uint32_t node, features;
    uint64_t formats, rates;
    uint8_t direction, low, high, reserved[5];
} pcm_info;
typedef struct {
    uint32_t stream;
    pcm_period samples;
    uint32_t status, latency;
} transfer;
typedef struct {
    split_ring queues[QUEUES];
    uint32_t command[6], response[17];
    uint32_t event[N][2];
    transfer pcm[2][SND_PERIODS];
} storage;
_Static_assert(sizeof(desc) == 16 && offsetof(split_ring, used) == PAGE &&
                   sizeof(split_ring) == 2 * PAGE,
               "split queue");
_Static_assert(sizeof(params) == 24 && sizeof(pcm_info) == 32 && sizeof(pcm_period) == 384,
               "sound wire format");
_Static_assert(3 * SND_PERIODS <= N && (N & (N - 1)) == 0, "queue bounds");

static volatile uint32_t *io;
static void *mapping;
static storage *dma;
static uint64_t bus;
static uint16_t sent[QUEUES], seen[QUEUES];
static device_stats stats;
static unsigned in_id, out_id;
static int active;

static void fence(void) {
    __asm__ volatile("dmb osh" ::: "memory");
}
static uint32_t rd(unsigned at) {
    uint32_t x = io[at / 4];
    fence();
    return x;
}
static void wr(unsigned at, uint32_t v) {
    fence();
    io[at / 4] = v;
    fence();
}
static uint64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + t.tv_nsec;
}
static void reset(void) {
    if (!active)
        return;
    wr(STATUS, 0);
    uint64_t end = now() + 200000000ull;
    while (rd(STATUS) != 0) {
        if (now() >= end) {
            fputs("Sound reset failed. Stop the isolated VM.\n", stderr);
            _Exit(30);
        }
    }
    active = 0;
}
static _Noreturn void error(const char *s) {
    fprintf(stderr, "sound: %s\n", s);
    exit(2); /* atexit resets the device before releasing shared pages */
}
static uint64_t address(const void *p) {
    return bus + (uintptr_t)p - (uintptr_t)dma;
}
static void locate(unsigned reg, const void *p) {
    uint64_t a = address(p);
    wr(reg, (uint32_t)a);
    wr(reg + 4, (uint32_t)(a >> 32));
}
static void prepare_queue(unsigned q) {
    split_ring *r = &dma->queues[q];
    wr(SELECT_QUEUE, q);
    if (rd(CAPACITY) < N || rd(stats.version == 1 ? FRAME_NUM : READY))
        error("queue missing, small or busy");
    r->driver.flags = 1; /* Poll for completions. Do not request IRQs. */
    wr(ENTRIES, N);
    if (stats.version == 1) {
        wr(ALIGNMENT, PAGE);
        wr(FRAME_NUM, (uint32_t)(address(r) / PAGE));
    } else {
        locate(TABLE_ADDR, r->chain);
        locate(DRIVER_ADDR, &r->driver);
        locate(DEVICE_ADDR, &r->used);
        wr(READY, 1);
    }
}
static void descriptor(unsigned q, unsigned i, void *p, unsigned size, unsigned flags) {
    dma->queues[q].chain[i] = (desc){address(p), size, flags, (flags & NEXT) ? i + 1 : 0};
}
static void submit(unsigned q, unsigned first) {
    if ((uint16_t)(sent[q] - seen[q]) >= N || first >= N)
        error("submission overflow");
    split_ring *r = &dma->queues[q];
    r->driver.head[sent[q] % N] = (uint16_t)first;
    fence();
    r->driver.idx = ++sent[q];
    fence();
}
static int pop(unsigned q, result *out) {
    volatile split_ring *r = &dma->queues[q];
    uint16_t count = (uint16_t)(r->used.idx - seen[q]);
    if (!count)
        return 0;
    if (count > (uint16_t)(sent[q] - seen[q]))
        error("unexpected completion count");
    fence();
    *out = r->used.item[seen[q]++ % N];
    if (out->id >= N)
        error("bad descriptor index");
    fence();
    return 1;
}
static void command(const void *request, unsigned len, unsigned output_len) {
    if (len > sizeof(dma->command) || output_len > sizeof(dma->response))
        error("control size");
    memcpy(dma->command, request, len);
    memset(dma->response, 0, sizeof(dma->response));
    descriptor(CONTROL, 0, dma->command, len, NEXT);
    descriptor(CONTROL, 1, dma->response, output_len, WRITE);
    submit(CONTROL, 0);
    wr(NOTIFY, CONTROL);
    result r;
    uint64_t end = now() + 1500000000ull;
    while (!pop(CONTROL, &r)) {
        if (now() > end)
            error("command timed out");
        struct timespec delay = {.tv_nsec = 100000};
        nanosleep(&delay, NULL);
    }
    if (r.id || r.length != output_len || dma->response[0] != SUCCESS) {
        fprintf(stderr, "request %x status %x length %u (expected %u)\n", dma->command[0],
                dma->response[0], r.length, output_len);
        error("control refused");
    }
}
static void simple(unsigned op, unsigned stream) {
    uint32_t request[] = {op, stream};
    command(request, sizeof(request), 4);
}
static void setup_stream(unsigned id) {
    params p = {PARAMS,   id, SND_PERIODS * sizeof(pcm_period), sizeof(pcm_period), 0, 2, PCM_16,
                RATE_16K, 0};
    command(&p, sizeof(p), 4);
    simple(PREPARE, id);
}
static void pcm(unsigned q, unsigned slot, const pcm_period *in) {
    unsigned head = slot * 3;
    transfer *p = &dma->pcm[q - TX][slot];
    p->stream = q == RX ? in_id : out_id;
    p->status = p->latency = 0;
    if (in)
        p->samples = *in;
    descriptor(q, head, &p->stream, 4, NEXT);
    descriptor(q, head + 1, &p->samples, sizeof(p->samples), NEXT | (q == RX ? WRITE : 0));
    descriptor(q, head + 2, &p->status, 8, WRITE);
    submit(q, head);
}
static transfer *complete(unsigned q, result r) {
    if (r.id % 3 || r.id / 3 >= SND_PERIODS)
        error("invalid PCM slot");
    transfer *p = &dma->pcm[q - TX][r.id / 3];
    if (r.length != (q == TX ? 8 : sizeof(pcm_period) + 8) || p->status != SUCCESS) {
        fprintf(stderr, "queue %u id %u length %u status %x\n", q, r.id, r.length, p->status);
        error("partial or failed PCM period");
    }
    return p;
}

void snd_open(void) {
    struct utsname u;
    if (uname(&u) || strcmp(u.sysname, "QNX") || strcmp(u.machine, "QEMU_virt") ||
        sysconf(_SC_PAGESIZE) != PAGE)
        error("unexpected machine");
    mapping = mmap(NULL, PAGE, PROT_READ | PROT_WRITE | PROT_NOCACHE, MAP_PHYS | MAP_SHARED,
                   NOFD, BASE - BASE % PAGE);
    if (mapping == MAP_FAILED) {
        perror("map virtio-mmio");
        exit(1);
    }
    io = (uint32_t *)mapping + (BASE % PAGE) / sizeof(uint32_t);
    if (rd(MAGIC) != 0x74726976 || rd(VENDOR) != 0x554d4551 || rd(DEVICE) != 25)
        error("expected QEMU sound device in slot 28");
    stats.version = rd(VERSION);
    if ((stats.version != 1 && stats.version != 2) || rd(STATUS))
        error("unsupported or in-use device");
    dma =
        mmap(NULL, sizeof(*dma), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_PHYS | MAP_ANON, NOFD, 0);
    if (dma == MAP_FAILED) {
        perror("allocate coherent DMA");
        exit(1);
    }
    memset(dma, 0, sizeof(*dma));
    off64_t base;
    size_t contiguous = 0;
    if (mlock(dma, sizeof(*dma)) || mem_offset64(dma, NOFD, sizeof(*dma), &base, &contiguous) ||
        contiguous < sizeof(*dma) || base <= 0 || base % PAGE)
        error("contiguous physical memory required");
    bus = (uint64_t)base;
    if (atexit(reset))
        error("register cleanup");
    active = 1;
    wr(STATUS, 0);
    if (rd(STATUS))
        error("reset");
    wr(STATUS, 1); /* ACKNOWLEDGE */
    wr(STATUS, 3); /* DRIVER */
    wr(ACCEPT_PAGE, 0);
    wr(ACCEPT, 0);
    if (stats.version == 2) {
        wr(OFFERED_PAGE, 1);
        if (!(rd(OFFERED) & 1))
            error("VERSION_1 not offered");
        wr(ACCEPT_PAGE, 1);
        wr(ACCEPT, 1);
        wr(STATUS, 11);
        if (!(rd(STATUS) & 8))
            error("feature negotiation");
    } else {
        wr(GUEST_PAGE, PAGE);
    }
    if (rd(STREAMS) != 2)
        error("two configured PCM streams required");
    for (unsigned q = 0; q < QUEUES; q++)
        prepare_queue(q);
    wr(STATUS, rd(STATUS) | 4);
    for (unsigned i = 0; i < N; i++) {
        descriptor(EVENT, i, dma->event[i], sizeof(dma->event[i]), WRITE);
        submit(EVENT, i);
    }
    wr(NOTIFY, EVENT);
    uint32_t query[] = {INFO, 0, 2, sizeof(pcm_info)};
    command(query, sizeof(query), 4 + 2 * sizeof(pcm_info));
    pcm_info fields[2];
    memcpy(fields, dma->response + 1, sizeof(fields));
    for (unsigned i = 0; i < 2; i++) {
        pcm_info f = fields[i];
        fprintf(stderr,
                "PCM %u direction %u channels %u-%u formats %" PRIx64 " rates %" PRIx64 "\n", i,
                f.direction, f.low, f.high, f.formats, f.rates);
        if (f.direction > 1 || f.low > 2 || f.high < 2 || !(f.formats & (1ull << PCM_16)) ||
            !(f.rates & (1ull << RATE_16K)))
            error("unsupported sound capabilities");
        if (f.direction)
            in_id = i;
        else
            out_id = i;
    }
    if (fields[0].direction == fields[1].direction)
        error("duplex streams required");
    setup_stream(out_id);
    setup_stream(in_id);
    stats.rate = 16000;
    stats.channels = 2;
}
void snd_start(void) {
    for (unsigned i = 0; i < SND_PERIODS; i++)
        pcm(RX, i, NULL);
    wr(NOTIFY, RX);
    simple(START, out_id);
    simple(START, in_id);
}
void snd_poll(void) {
    uint32_t irq = rd(INTERRUPT);
    if (irq)
        wr(ACK, irq);
    result r;
    while (pop(EVENT, &r)) {
        if (r.length != 8)
            error("short device event");
        stats.events++;
        if (dma->event[r.id][0] == XRUN)
            stats.xruns++;
        submit(EVENT, r.id);
        wr(NOTIFY, EVENT);
    }
    while (pop(TX, &r)) {
        if (r.id != 3 * (stats.playback % SND_PERIODS))
            error("out-of-order playback");
        stats.playback_latency_bytes = complete(TX, r)->latency;
        stats.playback++;
    }
}
int snd_read(pcm_period *out) {
    result r;
    if (!pop(RX, &r))
        return 0;
    if (r.id != 3 * (stats.capture % SND_PERIODS))
        error("out-of-order capture");
    transfer *p = complete(RX, r);
    *out = p->samples;
    stats.capture++;
    stats.capture_latency_bytes = p->latency;
    pcm(RX, r.id / 3, NULL);
    wr(NOTIFY, RX);
    return 1;
}
unsigned snd_outstanding(void) {
    return (uint16_t)(sent[TX] - seen[TX]);
}
int snd_write(const pcm_period *in) {
    if (snd_outstanding() >= SND_PERIODS)
        return 0;
    pcm(TX, sent[TX] % SND_PERIODS, in);
    wr(NOTIFY, TX);
    return 1;
}
device_stats snd_counts(void) {
    return stats;
}
void snd_stop(void) {
    simple(STOP, in_id);
    simple(STOP, out_id);
    simple(RELEASE, in_id);
    simple(RELEASE, out_id);
    reset();
    munmap(dma, sizeof(*dma));
    munmap(mapping, PAGE);
}
