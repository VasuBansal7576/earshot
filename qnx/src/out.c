#include "runtime.h"
#include <sys/neutrino.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
static pipeline_cfg engine_cfg(pipeline_cfg cfg) {
    /* Phone protocol -60 dB means mute; core engine uses -120 for exact zero. */
    if (cfg.speech_db <= -60)
        cfg.speech_db = -120;
    if (cfg.rest_db <= -60)
        cfg.rest_db = -120;
    return cfg;
}
#ifndef STUB_PIPELINE
void prepare_references(void);
void select_reference(const char *);
void pipeline_correction(const float *);
void pipeline_personal(const double *);
#endif
static int candidate_ok(const audio_block *x, const audio_block *raw) {
    if (x->id != raw->id || x->session != raw->session || x->seq != raw->seq ||
        x->arrival_ns != raw->arrival_ns || x->ready_ns < raw->arrival_ns)
        return 0;
    for (int i = 0; i < (x->multitrack ? 192 : 96); i++)
        if (!isfinite(x->audio[i]) || fabsf(x->audio[i]) > 1e4f)
            return 0;
    if (x->multitrack)
        for (int i = 0; i < 20; i++)
            if (!isfinite(x->levels[i]) || x->levels[i] < 0 || x->levels[i] > 1e4f)
                return 0;
    return 1;
}
int main(void) {
    es_setup(62, 1);
    shared_maps m = es_open(0, 0, 0, 1, 1);
    shared_ctl *c = m.ctl;
    int ch = es_channel(&c->out_pid, &c->out_chid);
    pipeline_cfg cfg = engine_cfg(c->cfg);
    unsigned cv = atomic_load(&c->cfg_version);
    pipeline_init(&cfg);
#ifndef STUB_PIPELINE
    prepare_references();
    select_reference(cfg.fit_profile);
#endif
    uint64_t last = 0, tr = 0, output_id = 0, last_seq = 0, last_finish = 0;
    unsigned session = 0;
    int silent_input = 2;
    struct _pulse p;
    for (;;) {
        if (MsgReceivePulse(ch, &p, sizeof(p), 0) < 0)
            continue;
        if (p.code != ES_PULSE_TICK)
            continue;
        uint64_t id = (uint32_t)p.value.sival_int;
        if (!id)
            continue;
        int host_repeat = id == last;
        audio_block raw, ai, b, big, small;
        if (!es_get(m.input, id, &raw))
            continue;
        last = id;
        uint64_t begin = es_now(), deadline = raw.arrival_ns + ES_PERIOD_NS;
        int fresh = !host_repeat && (raw.session != session || raw.seq != last_seq + 1);
        if (fresh)
            silent_input = 2;
        if (!host_repeat) {
            int nonzero = 0;
            for (int i = 0; i < ES_SAMPLES; i++)
                nonzero |= raw.audio[i] != 0;
            if (nonzero)
                silent_input = 0;
            else if (silent_input < 2)
                ++silent_input;
        }
        /* Even a freshly reset estimator has a small bias on exact zero.
         * Leave the delayed raw tail intact and never noise-gate quiet input. */
        int silent = silent_input >= 2;
        /* Arrival must precede the source block's fixed deadline, even if output wakes late. */
        int big_present = !host_repeat && es_get(m.ai, id, &big),
            small_present = !host_repeat && es_get(m.ai_small, id, &small);
        int big_status = big_present ? (big.ready_ns <= deadline ? 1 : 2) : 0,
            small_status = small_present ? (small.ready_ns <= deadline ? 1 : 2) : 0;
        if (big_status == 1 && !candidate_ok(&big, &raw))
            big_status = 3;
        if (small_status == 1 && !candidate_ok(&small, &raw))
            small_status = 3;
        /* In guided mode only the specialist estimates speech. Never combine
         * stems with a missing, stale or invalid specialist block. */
        if (big_status == 1 && big.multitrack && !raw.has_focus) {
            if (small_status != 1)
                big_status = 4;
            else {
                memcpy(big.audio, small.audio, 96 * sizeof(float));
                double power = 0;
                for (int i = 0; i < 96; i++)
                    power += (double)small.audio[i] * small.audio[i];
                big.levels[17] = (float)sqrt(power / 96);
                if (small.ready_ns > big.ready_ns)
                    big.ready_ns = small.ready_ns;
            }
        }
        int ready = !silent && big_status == 1;
        int ai_src = ready ? 2 : 0;
        if (ready)
            ai = big;
        if (!ready && !silent && small_status == 1) {
            ready = 1;
            ai_src = 1;
            ai = small;
        }
        if (!ready && !host_repeat && !silent)
            atomic_fetch_add(&c->ai_misses, 1);
        unsigned v = atomic_load_explicit(&c->cfg_version, memory_order_acquire);
        if (!(v & 1) && v != cv) {
            pipeline_cfg next = c->cfg;
            double taps[2][221];
            if (!strcmp(next.fit_profile, "personal"))
                memcpy(taps, c->custom_taps, sizeof(taps));
            atomic_thread_fence(memory_order_acquire);
            if (v == atomic_load(&c->cfg_version)) {
                cfg = engine_cfg(next);
                cv = v;
                pipeline_configure(&cfg);
#ifndef STUB_PIPELINE
                select_reference(cfg.fit_profile);
                if (!strcmp(cfg.fit_profile, "personal"))
                    pipeline_personal(&taps[0][0]);
#endif
            }
        }
        if (!host_repeat) {
            if (fresh) {
                pipeline_new_stream();
                session = raw.session;
                last_finish = 0;
            }
            last_seq = raw.seq;
        } else
            atomic_fetch_add(&c->host_repeats, 1);
        /* Use the result published for this exact block, never the last value
         * displayed by the phone. Lost or late monitoring opens stereo at unity. */
        unsigned slot = id % ES_RING;
        uint64_t seen = atomic_load_explicit(&c->safety_id[slot], memory_order_acquire);
        uint64_t safety_ns = seen == id ? atomic_load(&c->safety_stamp[slot]) : 0;
        int safety = seen == id ? atomic_load(&c->safety_result[slot]) : ES_MONITOR_UNAVAILABLE;
        if (safety == ES_MONITOR_UNAVAILABLE)
            atomic_fetch_add(&c->safety_missing, 1);
        else if (safety)
            atomic_fetch_add(&c->protected_blocks, 1);
        pipeline_stats st = {0};
        b = raw;
        /* Optional host voice estimate arrives with its original stereo room.
         * Only replace the speech candidate while BIG is healthy. The safety
         * detector and aligned residual always see the untouched mixture. */
        int focus = raw.has_focus && ai_src == 2;
        if (focus)
            memcpy(ai.audio, raw.focus, sizeof(raw.focus));
        atomic_store(&c->focused, focus);
        int active = !focus && ai_src == 2 && ai.multitrack;
        atomic_store(&c->multi_active, active);
        double speech = 0;
        if (ready && !active) {
            for (int i = 0; i < ES_FRAMES; i++)
                speech += (double)ai.audio[i] * ai.audio[i];
            speech = sqrt(speech / ES_FRAMES);
        }
        /* Envelope release bridges 6 ms blocks to a 10 Hz phone display.
         * Keep instantaneous levels available for measurement. */
        for (int j = 0; j < 20; j++) {
            float level = active ? ai.levels[j] : (j == 17 ? (float)speech : 0);
            float last_level = fresh ? 0 : atomic_load(&c->meter[j]);
            atomic_store(&c->levels[j], level);
            atomic_store(&c->meter[j], fmaxf(level, .97531f * last_level));
        }
        atomic_store(&c->meter_mask, active ? (1u << 20) - 1 : ready ? 1u << 17 : 0);
#ifndef STUB_PIPELINE
        pipeline_correction(active ? ai.audio + 96 : NULL);
#endif
        pipeline_process(raw.audio, ready ? ai.audio : NULL, ai_src, safety, b.audio, &st);
        uint64_t finish = es_now();
        b.id = ++output_id;
        b.ready_ns = finish;
        es_put(m.output, &b);
        if (last_finish && finish >= last_finish) {
            uint64_t interval = finish - last_finish;
            if (interval > 2 * ES_PERIOD_NS)
                atomic_fetch_add(&c->missed_intervals, 1);
            if (interval > atomic_load(&c->worst_interval_ns))
                atomic_store(&c->worst_interval_ns, interval);
        }
        last_finish = finish;
        atomic_fetch_add(&c->output_blocks, 1);
        atomic_store(&c->last_output_ns, finish);
        atomic_store(&c->ladder, st.ladder_step);
        atomic_store(&c->input_rms, st.input_rms);
        atomic_store(&c->output_rms, st.output_rms);
        atomic_store(&c->peak, st.peak);
        atomic_store(&c->gr_db, st.gain_reduction_db);
        atomic_store(&c->slack_ms, 6.0 - (double)(finish - begin) / 1e6);
        unsigned spos = atomic_load(&c->slack_pos);
        atomic_store(&c->slack_history[spos % 20], 6.0 - (double)(finish - begin) / 1e6);
        atomic_store(&c->slack_pos, spos + 1);
        if (st.clamped)
            atomic_fetch_add(&c->clamped, 1);
        int nonzero = 0;
        for (int i = 0; i < ES_SAMPLES; i++)
            if (b.audio[i] != 0)
                nonzero = 1;
        if (!nonzero)
            atomic_fetch_add(&c->silent_blocks, 1);
        trace_block t = {.session = raw.session,
                         .safety_ready_ns = safety_ns,
                         .id = ++tr,
                         .seq = raw.seq,
                         .arrival_ns = raw.arrival_ns,
                         .ai_ready_ns = ready ? ai.ready_ns : 0,
                         .finish_ns = finish,
                         .ladder = st.ladder_step,
                         .safety = safety,
                         .host_repeat = host_repeat,
                         .ai_candidate = ai_src,
                         .big_status = big_status,
                         .small_status = small_status,
                         .big_ready_ns = big_present ? big.ready_ns : 0,
                         .small_ready_ns = small_present ? small.ready_ns : 0,
                         .peak = st.peak,
                         .gr_db = st.gain_reduction_db,
                         .slack_ms = 6.0 - (double)(finish - begin) / 1e6};
        es_trace_put(m.trace, &t);
    }
}
