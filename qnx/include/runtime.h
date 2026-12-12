#ifndef EARSHOT_RUNTIME_H
#define EARSHOT_RUNTIME_H
#include <stdatomic.h>
#include <stdint.h>
#include <sys/types.h>
#include "pipeline.h"
#define ES_FRAMES 96
#define ES_SAMPLES 192
#define ES_PERIOD_NS 6000000ULL
#define ES_RING 64
#define ES_TRACE 4096
#define ES_PULSE_TICK 1
#define ES_PULSE_INPUT 2
#define ES_PULSE_CHAOS 4
#define ES_VERSION 0x45530406
/* Wire is little endian u64 sequence, u64 host monotonic ns, 192 f32. */
typedef struct {
    uint64_t seq, host_ns;
    float audio[ES_SAMPLES];
} wire_block;
_Static_assert(sizeof(wire_block) == 784, "wire layout");
typedef struct {
    uint64_t id, seq, host_ns, arrival_ns, ready_ns;
    uint64_t step_begin_ns, step_end_ns; /* Monotonic wall time around ai_step only. */
    float audio[ES_SAMPLES];
    float levels[20];
    int multitrack, has_focus;
    unsigned session;
    float focus[96];
} audio_block;
typedef struct {
    _Atomic uint64_t guard;
    audio_block value;
} audio_slot;
typedef struct {
    _Atomic uint64_t head;
    _Atomic int owner_pid, owner_chid, ready_pid;
    _Atomic uint64_t heartbeat, errors;
    audio_slot slot[ES_RING];
} audio_ring;
typedef struct {
    uint64_t id, seq, arrival_ns, ai_ready_ns, finish_ns;
    int ladder, safety, host_repeat, ai_candidate;
    int big_status, small_status; /* 0 absent at decision,1 present/on-time,2 present/late,3
                                     invalid,4 guided speech unavailable */
    uint64_t big_ready_ns, small_ready_ns, safety_ready_ns;
    unsigned session;
    float peak, gr_db;
    double slack_ms;
} trace_block;
typedef struct {
    _Atomic uint64_t guard;
    trace_block value;
} trace_slot;
typedef struct {
    _Atomic uint64_t head;
    trace_slot slot[ES_TRACE];
} trace_ring;
typedef struct {
    uint32_t version;
    _Atomic int io_pid, io_chid, out_pid, out_chid, ai_pid, ai_chid, safety_pid, safety_chid;
    _Atomic int chaos_pid, chaos_chid, ai_ready_pid, small_pid, small_chid, small_ready_pid;
    _Atomic uint64_t small_restarts;
    _Atomic uint64_t ticks, host_underruns, ai_misses, silent_blocks, output_blocks;
    _Atomic uint64_t tx_drops, trace_lost, restarts, ai_errors, late_ticks, alarms, clamped;
    _Atomic uint64_t active_id, last_input_ns, last_output_ns, ai_last_ns;
    _Atomic uint64_t safety_until_ns, inject_until_ns, loud_until_ns, event_serial;
    _Atomic uint64_t safety_stamp[ES_RING], safety_id[ES_RING];
    _Atomic int safety_result[ES_RING];
    _Atomic uint64_t safety_missing, missed_intervals, worst_interval_ns, invalid_input;
    _Atomic uint64_t source_blocks, host_repeats, protected_blocks, source_sessions;
    _Atomic uint64_t blocked_ticks;
    _Atomic int streaming, high_res_timer;
    _Atomic int safety_class, ladder, chaos_action, last_alarm_class;
    _Atomic int action_pid, action_rc, stopped_pid, resume_rc;
    _Atomic uint64_t action_serial, action_ns, resume_ns;
    _Atomic double last_alarm_unix, slack_history[20];
    _Atomic unsigned slack_pos;
    _Atomic unsigned cfg_version;
    _Atomic int multitrack, multi_active, focused, horn;
    _Atomic float gains[20], levels[20], meter[20], track_rest;
    _Atomic unsigned meter_mask;
    double custom_taps[2][221];
    int bands[12];
    pipeline_cfg cfg;
    char preset[16], empathy[16];
    _Atomic float input_rms, output_rms, peak, gr_db;
    _Atomic double slack_ms;
} shared_ctl;
typedef struct {
    shared_ctl *ctl;
    audio_ring *input, *ai, *ai_small, *output;
    trace_ring *trace;
} shared_maps;
uint64_t es_now(void);
void es_die(const char *what);
void es_setup(int priority, unsigned runmask);
void *es_map(const char *name, size_t len, int writable, int create);
shared_maps es_open(int create, int input_w, int ai_w, int output_w, int trace_w);
void es_put(audio_ring *r, const audio_block *b);
int es_get(const audio_ring *r, uint64_t id, audio_block *b);
void es_trace_put(trace_ring *r, const trace_block *b);
int es_trace_get(const trace_ring *r, uint64_t id, trace_block *b);
int es_channel(_Atomic int *pid, _Atomic int *chid);
int es_connect(int pid, int chid);
int es_notify(int *coid, int pid, int chid, int priority, int code, int value);
int es_listener(int port);
void es_nonblock(int fd);
void es_stats(shared_ctl *c, char *dst, size_t cap);
int es_command(shared_ctl *c, const char *kind, const char *value);
#endif
