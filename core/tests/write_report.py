"""Render actual frozen development and held-out evidence, including failed gates."""
from pathlib import Path
if (Path(__file__).resolve().parents[1]/'validation/safety90/outcome.json').exists():
    from write_safety90_report import main
    main()
    raise SystemExit(0)
from verify_freeze import verify_frozen
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;OUT=CORE/'out'
dev=json.loads((OUT/'development_safety_events.json').read_text());held=json.loads((OUT/'heldout_safety_events.json').read_text());baseline=json.loads((OUT/'baseline/safety_events.json').read_text())
freeze=json.loads((OUT/'detector_freeze.json').read_text());timing=json.loads((OUT/'safety_timing.json').read_text());fit=json.loads((OUT/'fit_results.json').read_text());pipeline=json.loads((OUT/'pipeline_results.json').read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
verify_frozen(ROOT,OUT/'detector_freeze.json')
assert sha(OUT/'detector_freeze.json')==held['freeze_sha256']
assert dev['bridge_sha256']==held['bridge_sha256']==sha(OUT/'eval_bridge.dylib')
a={x['wav_sha256'] for x in baseline['alarm_free_scenes']};b={x['wav_sha256'] for x in held['alarm_free_scenes']};assert not a&b
assert not ({x['scene'] for x in baseline['alarm_free_scenes']}&{x['scene'] for x in held['alarm_free_scenes']})
assert not ({e['seed'] for e in dev['events']}&{e['seed'] for e in held['events']})
log=(OUT/'test.log').read_text();san=(OUT/'sanitizer.log').read_text();accept=(OUT/'latency_acceptance.log').read_text()
assert 'ASan + UBSan PASS' in san and 'safety evaluation heldout complete' in log
rows=[];old_rows=[];timely_rows=[]
for kind in ['wail','yelp','hilo','T3','T4']:
    d=dev['summary']['classes'][kind];h=held['summary']['classes'][kind];old=baseline['summary']['classes'][kind]
    rows.append(f'| {kind} | {d["detected"]}/100 | {d["p50_latency_s"]:.3f} | {d["p99_latency_s"]:.3f} | {h["detected"]}/100 | {h["p50_latency_s"]:.3f} | {h["p99_latency_s"]:.3f} |')
    old_rows.append(f'| {kind} | {old["p50_latency_s"]:.3f} / {old["p99_latency_s"]:.3f} | {h["p50_latency_s"]:.3f} / {h["p99_latency_s"]:.3f} |')
    limit=1.6 if kind=='T3' else 2
    counts=[]
    for data in [dev,held]:
        events=[e for e in data['events'] if e['class']==kind]
        count=sum(e['latency_s'] is not None and e['latency_s']<=limit for e in events)
        maximum=max(e['latency_s'] for e in events if e['latency_s'] is not None)
        counts.append((count,maximum))
    timely_rows.append(f'| {kind} | {limit:.1f} | {counts[0][0]}/100 | {counts[0][1]:.3f} | {counts[1][0]}/100 | {counts[1][1]:.3f} |')
miss_rows=[]
for split,data in [('Development',dev),('Held-out',held)]:
    misses=[e for e in data['events'] if e['latency_s'] is None]
    if not misses:miss_rows.append(f'- {split}: no missed events in its 500-event run.')
    for e in misses:
        miss_rows.append(f'- {split} event {e["number"]}: **{e["class"]}**, {e["snr_db"]:.3f} dB SNR, `{e["background"]}`, event seed {e["seed"]}; pre-onset safety active: {e["pre_onset_active"]}.')
late_rows=[]
for split,data in [('Development',dev),('Held-out',held)]:
    for e in data['events']:
        if e['class']=='T4' and e['latency_s'] is not None and e['latency_s']>2:
            late_rows.append(f'- {split} T4 event {e["number"]}: {e["latency_s"]:.3f} s, {e["snr_db"]:.3f} dB, `{e["background"]}`. It did not trigger until the next 5.8 s cycle.')
meta={'written_utc':datetime.now(timezone.utc).isoformat(),'freeze_sha256':sha(OUT/'detector_freeze.json'),'heldout_background_sha_overlap_with_development':0,'event_seed_overlap':0,'detector_bridge_sha256':held['bridge_sha256'],'abi_adapter_unchanged_from_accepted_baseline':subprocess.run(['git','diff','--exit-code','--','core/adapter.c','core/adapter.h'],cwd=ROOT,capture_output=True).returncode==0,'source_sha256':{str(p.relative_to(CORE)):sha(p) for p in sorted([*CORE.glob('*.c'),*CORE.glob('*.h'),CORE/'Makefile',*CORE.glob('tests/*.c'),*CORE.glob('tests/*.py')])}}
(OUT/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
d=dev['summary'];h=held['summary'];t=timing
report=f'''# Earshot core: faster provisional admission and frozen held-out evaluation

**The new Law 2 acceptance targets are not met. Use the held-out numbers for public claims.** The frozen detector opened on all **500/500 held-out events**, but generated **19 false alert episodes/hour** (limit 10). Held-out siren p99 latency is **2.870–3.225 s** (limit 2 s); hi-lo median is **1.046 s** (limit 1 s). T3 median improved to **1.163 s**. T4 median stayed at **0.719 s**, but its held-out p99 is **6.516 s** because three first cycles were missed. The evidence does not support making a fast, reliable danger guarantee the video centrepiece.

Work stayed in `core/`; no commits. The adapter's exported ABI and configuration behavior are unchanged. All seven C unit tests, full development/held-out measurement runs, ASan/UBSan tests and the 1M-block timing completed. **`make acceptance` deliberately fails** on the unmet targets; a passing runtime/unit test run does not mean Law 2 acceptance passed.

## What changed

The original loudest-peak detector required a 1.536 s history and could ignore a weak siren under a louder talker. A new bounded provisional path follows up to **12 locally prominent spectral ridges**, retaining 128 blocks per track. It evaluates 64/128-block coherent trajectories, fits a short slow glide, and checks an A–B–A two-note alternation for hi-lo. Continuity, modulation range, variation and local spectral contrast reject many fragmented speech peaks. The two-note check uses three note windows rather than admitting any single musical note change. The longer pitch history remains an independent confirmation path; its direction-change check was tightened from 45 to 16. No FFT/library/OS dependency was added.

For T3, a separate provisional timing window checks the first pulse, its gap, and the first part of the **second** pulse. It can open during that second beep rather than waiting for all three beeps and the long pause. The original full T3 template remains a confirmation check. T4's four-pulse template and thresholds were not changed.

Provisional cues open the exact same raw danger path returned by `safety_process()`. `Safety.provisional` and `confirmed_class` distinguish the internal states; the unchanged integer QNX ABI does not expose confidence separately. A full cue marks the class confirmed; otherwise admission is provisional, and it expires **334 blocks (2.004 s) after the last supporting cue**. Repeated fast cues refresh the hold. Confirmation is additional DSP support, not ground-truth certainty. Unit tests now assert clean first admissions ≤1.0 s for the siren, ≤1.6 s for T3 and ≤0.95 s for T4, and verify the first siren/T3 admission is provisional.

The final held-out run opened provisionally first for **{sum(e['initial_provisional'] is True for e in held['events'])} events**. At least one intended-class long confirmation occurred within the 10 s window for **{sum(e['confirmation_latency_s'] is not None for e in held['events'])}/500 events**; initial admission metrics below include provisional events. This is intentionally not presented as 500 confirmed danger classifications.

## Development / held-out protocol and freeze

Development data is the original 500-event seed **20261211** and all 66 alarm-free kitchen/park eval scenes previously used in tuning. Every one of those backgrounds had already been exposed, so none was relabeled held-out.

The detector and harness were frozen at **{freeze['frozen_utc']}**, before fresh held-out generation or measurement. The source/flags/generator hashes and predeclared seed ranges are in [out/detector_freeze.json](out/detector_freeze.json), SHA-256 `{meta['freeze_sha256']}`. Evaluation checks every frozen source before and after a held-out run. The exact loaded bridge hash is recorded in both event files; both runs used `{held['bridge_sha256']}`. No detector threshold or source change was made after observing the held-out results.

Portable evidence copies are retained under `core/validation/`, including the freeze, both event records, acceptance results and final logs. A fresh checkout can restore the byte-identical freeze with `mkdir -p core/out` followed by `cp core/validation/freeze.json core/out/detector_freeze.json` before running the targets. This restores the existing freeze; it does not create a new one.

[Interactive development/held-out comparison](validation/comparison.html).

Only after freezing, `tests/make_heldout.py` called the existing `world/scenes.py::generate_scene` API for **66 new 6 s scenes**, alternating kitchen/park, with seeds **900000–900065** and cycling the three existing CIPIC subjects. All output and stems are in `core/out/heldout_scenes/`. This uses the explicit programmatic seed because the world's batch eval CLI fixes its seed range at 10000+i, irrespective of `--seed`. `scene.json` checks confirm none of the fresh scenes contains a siren, alarm, horn or danger source. Scene IDs and WAV SHA-256 hashes have **zero overlap** with development. Scene metadata, source attributions and an index are retained.

Held-out added-event seed is **20360107**. It shares no per-event RNG seed with the development run. Each split has 100 each of Doppler wail, Doppler yelp, Doppler hi-lo, T3 and T4, active-event stereo SNRs evenly spanning -10…+10 dB, random onsets 0.35–0.85 s and random ear delay/level offsets. Events last in a 10 s observation window; the six-second background is randomly offset/tiled. Sirens use the unchanged world's physical time-varying Doppler function. Exact event seeds, backgrounds, offsets, measured SNRs, initial provisional status and confirmation times are in [out/development_safety_events.json](out/development_safety_events.json) and [out/heldout_safety_events.json](out/heldout_safety_events.json).

This is a **scene/seed holdout**, not an asset/speaker/HRTF/synthesis-family holdout: fresh scenes reuse the existing LibriSpeech recordings, CC0 ambience, HRTFs and alarm/siren synthesizer. It provides a genuine test against untuned scene realizations but does not establish generalization to real emergency recordings or clinical/safety use.

Each split's false-alert test concatenates/repeats its 396 unique seconds to exactly one hour, carrying state through boundaries and using no hiding fades. Thus these are hours of playback, not hours of independent recordings. Development produced {d['false_alarms_per_hour']} episodes ({d['false_active_s']:.3f} active seconds); held-out produced **{h['false_alarms_per_hour']} episodes ({h['false_active_s']:.3f} active seconds)**. All held-out false episodes were siren-class, in `heldout_900005_park` (10) and `heldout_900036_kitchen` (9); counts include their repeated playback. They were not removed or used to retune.

## Measured initial-admission latency, seconds

A correct detection requires a new intended-class activation after the known event onset. A pre-onset alert is not credited. Timestamps are block ends with 6 ms quantization. p50/p99 below are NumPy's interpolated quantiles of **detected events only**. Miss counts are shown explicitly; do not interpret these quantiles as including missed detections.

| Class | Dev detected | Dev p50 | Dev p99 | Held-out detected | Held-out p50 | Held-out p99 |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

Development: **{d['detected_correct_class']}/500 ({100*d['detection_rate']:.1f}%)**, overall detected-event p50/p99 **{d['p50_latency_s_detected_only']:.3f}/{d['p99_latency_s_detected_only']:.3f} s**. Held-out: **{h['detected_correct_class']}/500 ({100*h['detection_rate']:.1f}%)**, overall **{h['p50_latency_s_detected_only']:.3f}/{h['p99_latency_s_detected_only']:.3f} s**. The better held-out detection count does not compensate for its worse false rate, hi-lo median and CO tail latency.

| Class | Earlier accepted development p50 / p99 | New held-out p50 / p99 |
|---|---:|---:|
{chr(10).join(old_rows)}

The earlier numbers are retained in [out/baseline/REPORT.md](out/baseline/REPORT.md) and its original event file. They are not independent baseline held-out results.

To expose tails that an interpolated p99 can obscure, the following includes every event in its denominator and also publishes the maximum successful latency:

| Class | Deadline, s | Dev within deadline | Dev max, s | Held-out within deadline | Held-out max, s |
|---|---:|---:|---:|---:|---:|
{chr(10).join(timely_rows)}

### Misses and CO cycle failures

{chr(10).join(miss_rows)}

The two original development T4 misses remain explicit. The added hi-lo development miss had safety active before onset, so it receives no new-event credit even though the danger path was already open. There were **zero held-out misses within 10 s**, but three CO events required the next cycle:

{chr(10).join(late_rows)}

The T4 median therefore stayed fast while its held-out tail failed badly. This is not claimed as “T4 speed preserved.”

## Acceptance result

The aggregate 99% detection threshold passed in both sets. T3 median passed in both sets. Wail/yelp medians passed in both sets; hi-lo median passed only development. **Every siren p99 failed the 2 s target in both sets. Held-out false alarms failed the ≤10/hour limit.** The T4 held-out tail also regressed. The complete mechanically checked values are in [out/latency_acceptance.json](out/latency_acceptance.json); `make -C core acceptance` exits nonzero on unmet numeric targets. No post-holdout tuning was done to make these failures disappear.

## Full regression and timing

Commands actually run:

```sh
make -C core test       # seven unit tests + full development chain + 1M timing + held-out evaluation; exit 0
make -C core sanitize   # seven ASan/UBSan unit binaries; exit 0
make -C core acceptance # explicit requested detection/latency/false-alert gates; exit 2 from make (failed gates)
```

The test target measures and retains the held-out results; its successful exit is runtime/reference correctness. The separate acceptance target is the failed product-performance gate. To reproduce fresh held-out files, remove only that generated scene directory and run the same target; it rebuilds the same predeclared seed set without refreezing thresholds. `freeze_detector.py` refuses to overwrite an existing freeze.

The 1M-call timing probe was rerun **after freezing**. It measures Earshot's detector only, around each call using a host monotonic clock, with precomputed runs of noise/silence/nonfinite input, siren, T3 and T4. Results on this Apple M4:

- **{t['blocks']:,} blocks**, p50 **{t['p50_us']:.3f} µs**, p99 **{t['p99_us']:.3f} µs**, worst observed **{t['worst_observed_us']:.3f} µs**.
- Calls over 6 ms: **{t['over_6ms']}**; complete probe elapsed **{t['elapsed_s']:.3f} s**. Raw native little-endian uint64 durations: `out/safety_bench_ns.bin`; summary: `out/safety_timing.json`.
- No mathematical WCET guarantee, OS benchmark, QNX detector timing or whole-system deadline result is claimed. Host preemption/clock quantization is included. Every new ridge/window loop has a fixed upper bound and uses fixed state/stack storage, with no heap or OS calls in process.

Build flags remain `-std=c11 -O2 -Wall -Wextra -Werror -pedantic`; fast-math builds are rejected. ASan/UBSan passed the expanded clean-latency/provisional tests as well as all limiter, fit, ladder, mixer, pipeline and exact adapter-ABI tests.

## Audio-chain reference evidence and limits

The six modules and exact QNX singleton adapter remain implemented. `adapter.c/h` have no diff from the accepted baseline, and the authoritative qnx headers were not edited. The stereo 64-sample raw alignment, one-block equal-power ladder/danger transitions, speech-plus-stereo-residual mixer, cached NAL-R runtime profiles are unchanged. The integrated limiter/gain policy is corrected as described in the gain-fix report above. The caller still supplies deadline-eligible, warmed-up, source-timestamp inverse-AGC-restored AI output.

Re-running the 10,000 loudness attacks produced peak **0.501187205**, below the -6 dBFS ceiling **0.501187234**, with maximum commanded-gain rise **0.100000000 dB/block** and 1,445 injected NaN/Inf fault blocks. Nonfinite blocks become silence with a counter; gain cap and stereo-linked peak limiting remain after fitting. The former raw-relative gain envelope was removed by the integrated gain-ratchet fix documented above. Current fitted peaks alone drive attenuation; commanded gain is capped/slew-limited separately from immediate peak release. The below-ceiling RAW transparency regression remains exact.

All eight profile/ear analytic NAL-R references and live 16 kHz FIR band responses passed again (worst response error {max(x['live_FIR_16k_response_error_db'] for x in fit['checks']):.3g} dB). All original 44.1 kHz NPZ arrays were read and checked; their C convolution error remains at most {max(x['original_taps_convolution_max_error'] for x in fit['checks']):.3g}. The independent 4-band demo compressor still has no PyClarity compressor parity claim. Its 20 steady-state I/O points remain in `out/fit_results.json` and [out/compression_curves.png](out/compression_curves.png). FIR group delay when enabled is 6.875 ms; profile changes preserve history without a separately validated profile crossfade.

The actual RAW-only scene render was rerun: [out/talk_with_friend_raw_pipeline.wav](out/talk_with_friend_raw_pipeline.wav), {pipeline['frames']} frames, 16 kHz stereo float, peak {pipeline['peak']:.9f}, faults {pipeline['faults']}. Its source hash is `{pipeline['source_sha256']}` and output hash `{pipeline['output_sha256']}`. Difference from unbounded delayed raw is expected because limiting is active.

The original physical limits still apply: safety entry fades for one 6 ms block; raw alignment adds 4 ms even on fallback; opposite-phase AI can cancel some raw waveform; fit/compression alter levels; and output cannot simultaneously exceed an above-ceiling input while obeying the ceiling. Law 3 remains authoritative. This implementation does not prove universal post-limiter danger level ≥ input. The optional horn is only clean-tested and disabled in this evaluation/runtime adapter; 520 Hz alarms remain unimplemented. No real emergency corpus, acoustic SPL, subjective listening, medical/safety validation or QNX process/priority/isolation validation was run here.

## Pasted final output

`make -C core test`, exit 0:

```text
{log.rstrip()}
```

`make -C core sanitize`, exit 0:

```text
{san.rstrip()}
```

`make -C core acceptance`, expected failed gate (make exit 2):

```text
{accept.rstrip()}
```
'''
gain_note=(CORE/'GAIN_FIX_REPORT.md').read_text() if (CORE/'GAIN_FIX_REPORT.md').exists() else ''
(CORE/'REPORT.md').write_text(gain_note+'\n\n---\n\n'+report if gain_note else report)
print(f'wrote {CORE/"REPORT.md"}; freeze verified; held-out failures retained')
