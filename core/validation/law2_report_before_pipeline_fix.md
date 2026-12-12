# Earshot core: faster provisional admission and frozen held-out evaluation

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../../docs/evidence/field/RESULTS.md) and [current commands](../../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

**The new Law 2 acceptance targets are not met. Use the held-out numbers for public claims.** The frozen detector opened on all **500/500 held-out events**, but generated **19 false alert episodes/hour** (limit 10). Held-out siren p99 latency is **2.870–3.225 s** (limit 2 s); hi-lo median is **1.046 s** (limit 1 s). T3 median improved to **1.163 s**. T4 median stayed at **0.719 s**, but its held-out p99 is **6.516 s** because three first cycles were missed. The evidence does not support making a fast, reliable danger guarantee the video centrepiece.

Work stayed in `core/`; no commits. The adapter's exported ABI and configuration behavior are unchanged. All seven C unit tests, full development/held-out measurement runs, ASan/UBSan tests and the 1M-block timing completed. **`make acceptance` deliberately fails** on the unmet targets; a passing runtime/unit test run does not mean Law 2 acceptance passed.

## What changed

The original loudest-peak detector required a 1.536 s history and could ignore a weak siren under a louder talker. A new bounded provisional path follows up to **12 locally prominent spectral ridges**, retaining 128 blocks per track. It evaluates 64/128-block coherent trajectories, fits a short slow glide, and checks an A–B–A two-note alternation for hi-lo. Continuity, modulation range, variation and local spectral contrast reject many fragmented speech peaks. The two-note check uses three note windows rather than admitting any single musical note change. The longer pitch history remains an independent confirmation path; its direction-change check was tightened from 45 to 16. No FFT/library/OS dependency was added.

For T3, a separate provisional timing window checks the first pulse, its gap, and the first part of the **second** pulse. It can open during that second beep rather than waiting for all three beeps and the long pause. The original full T3 template remains a confirmation check. T4's four-pulse template and thresholds were not changed.

Provisional cues open the exact same raw danger path returned by `safety_process()`. `Safety.provisional` and `confirmed_class` distinguish the internal states; the unchanged integer QNX ABI does not expose confidence separately. A full cue marks the class confirmed; otherwise admission is provisional, and it expires **334 blocks (2.004 s) after the last supporting cue**. Repeated fast cues refresh the hold. Confirmation is additional DSP support, not ground-truth certainty. Unit tests now assert clean first admissions ≤1.0 s for the siren, ≤1.6 s for T3 and ≤0.95 s for T4, and verify the first siren/T3 admission is provisional.

The final held-out run opened provisionally first for **399 events**. At least one intended-class long confirmation occurred within the 10 s window for **499/500 events**; initial admission metrics below include provisional events. This is intentionally not presented as 500 confirmed danger classifications.

## Development / held-out protocol and freeze

Development data is the original 500-event seed **20261211** and all 66 alarm-free kitchen/park eval scenes previously used in tuning. Every one of those backgrounds had already been exposed, so none was relabeled held-out.

The detector and harness were frozen at **2026-12-11T18:01:40.876132+00:00**, before fresh held-out generation or measurement. The source/flags/generator hashes and predeclared seed ranges are in `out/detector_freeze.json`, SHA-256 `5f3ecb051519e2dd39e64d90cbe6add42a154d619c2919957ed04c381b6ae8da`. Evaluation checks every frozen source before and after a held-out run. The exact loaded bridge hash is recorded in both event files; both runs used `4d8789d76c05d4da9636e1fc6a6469fc691f13849b8f1fa02eedcf855ccc5c4c`. No detector threshold or source change was made after observing the held-out results.

Portable evidence copies are retained under `core/validation/`, including the freeze, both event records, acceptance results and final logs. A fresh checkout can restore the byte-identical freeze with `mkdir -p core/out` followed by `cp core/validation/freeze.json core/out/detector_freeze.json` before running the targets. This restores the existing freeze; it does not create a new one.

[Interactive development/held-out comparison](comparison.html).

Only after freezing, `tests/make_heldout.py` called the existing `world/scenes.py::generate_scene` API for **66 new 6 s scenes**, alternating kitchen/park, with seeds **900000–900065** and cycling the three existing CIPIC subjects. All output and stems are in `core/out/heldout_scenes/`. This uses the explicit programmatic seed because the world's batch eval CLI fixes its seed range at 10000+i, irrespective of `--seed`. `scene.json` checks confirm none of the fresh scenes contains a siren, alarm, horn or danger source. Scene IDs and WAV SHA-256 hashes have **zero overlap** with development. Scene metadata, source attributions and an index are retained.

Held-out added-event seed is **20360107**. It shares no per-event RNG seed with the development run. Each split has 100 each of Doppler wail, Doppler yelp, Doppler hi-lo, T3 and T4, active-event stereo SNRs evenly spanning -10…+10 dB, random onsets 0.35–0.85 s and random ear delay/level offsets. Events last in a 10 s observation window; the six-second background is randomly offset/tiled. Sirens use the unchanged world's physical time-varying Doppler function. Exact event seeds, backgrounds, offsets, measured SNRs, initial provisional status and confirmation times are in `out/development_safety_events.json` and `out/heldout_safety_events.json`.

This is a **scene/seed holdout**, not an asset/speaker/HRTF/synthesis-family holdout: fresh scenes reuse the existing LibriSpeech recordings, CC0 ambience, HRTFs and alarm/siren synthesizer. It provides a genuine test against untuned scene realizations but does not establish generalization to real emergency recordings or clinical/safety use.

Each split's false-alert test concatenates/repeats its 396 unique seconds to exactly one hour, carrying state through boundaries and using no hiding fades. Thus these are hours of playback, not hours of independent recordings. Development produced 9 episodes (18.090 active seconds); held-out produced **19 episodes (38.364 active seconds)**. All held-out false episodes were siren-class, in `heldout_900005_park` (10) and `heldout_900036_kitchen` (9); counts include their repeated playback. They were not removed or used to retune.

## Measured initial-admission latency, seconds

A correct detection requires a new intended-class activation after the known event onset. A pre-onset alert is not credited. Timestamps are block ends with 6 ms quantization. p50/p99 below are NumPy's interpolated quantiles of **detected events only**. Miss counts are shown explicitly; do not interpret these quantiles as including missed detections.

| Class | Dev detected | Dev p50 | Dev p99 | Held-out detected | Held-out p50 | Held-out p99 |
|---|---:|---:|---:|---:|---:|---:|
| wail | 100/100 | 0.577 | 2.722 | 100/100 | 0.611 | 3.025 |
| yelp | 100/100 | 0.706 | 2.988 | 100/100 | 0.701 | 2.870 |
| hilo | 99/100 | 0.977 | 4.152 | 100/100 | 1.046 | 3.225 |
| T3 | 100/100 | 1.172 | 2.181 | 100/100 | 1.163 | 2.243 |
| T4 | 98/100 | 0.719 | 0.923 | 100/100 | 0.719 | 6.516 |

Development: **497/500 (99.4%)**, overall detected-event p50/p99 **0.783/3.465 s**. Held-out: **500/500 (100.0%)**, overall **0.774/3.225 s**. The better held-out detection count does not compensate for its worse false rate, hi-lo median and CO tail latency.

| Class | Earlier accepted development p50 / p99 | New held-out p50 / p99 |
|---|---:|---:|
| wail | 2.176 / 4.880 | 0.611 / 3.025 |
| yelp | 2.882 / 5.819 | 0.701 / 2.870 |
| hilo | 1.587 / 5.177 | 1.046 / 3.225 |
| T3 | 3.424 / 3.674 | 1.163 / 2.243 |
| T4 | 0.719 / 0.923 | 0.719 / 6.516 |

The earlier numbers are retained in `out/baseline/REPORT.md` and its original event file. They are not independent baseline held-out results.

To expose tails that an interpolated p99 can obscure, the following includes every event in its denominator and also publishes the maximum successful latency:

| Class | Deadline, s | Dev within deadline | Dev max, s | Held-out within deadline | Held-out max, s |
|---|---:|---:|---:|---:|---:|
| wail | 2.0 | 94/100 | 3.022 | 96/100 | 3.025 |
| yelp | 2.0 | 87/100 | 3.744 | 94/100 | 3.633 |
| hilo | 2.0 | 84/100 | 4.184 | 88/100 | 3.352 |
| T3 | 1.6 | 96/100 | 2.346 | 92/100 | 2.329 |
| T4 | 2.0 | 97/100 | 6.497 | 97/100 | 6.519 |

### Misses and CO cycle failures

- Development event 249: **T4**, -9.394 dB SNR, `scene_0182_kitchen`, event seed 2032252998; pre-onset safety active: False.
- Development event 423: **hilo**, 5.556 dB SNR, `scene_0075_park`, event seed 2303342707; pre-onset safety active: True.
- Development event 457: **T4**, -5.354 dB SNR, `scene_0062_kitchen`, event seed 4277914727; pre-onset safety active: False.
- Held-out: no missed events in its 500-event run.

The two original development T4 misses remain explicit. The added hi-lo development miss had safety active before onset, so it receives no new-event credit even though the danger path was already open. There were **zero held-out misses within 10 s**, but three CO events required the next cycle:

- Development T4 event 363: 6.497 s, -7.374 dB, `scene_0008_kitchen`. It did not trigger until the next 5.8 s cycle.
- Held-out T4 event 281: 6.138 s, -6.364 dB, `heldout_900028_kitchen`. It did not trigger until the next 5.8 s cycle.
- Held-out T4 event 334: 6.516 s, -6.162 dB, `heldout_900058_kitchen`. It did not trigger until the next 5.8 s cycle.
- Held-out T4 event 370: 6.519 s, -5.758 dB, `heldout_900014_kitchen`. It did not trigger until the next 5.8 s cycle.

The T4 median therefore stayed fast while its held-out tail failed badly. This is not claimed as “T4 speed preserved.”

## Acceptance result

The aggregate 99% detection threshold passed in both sets. T3 median passed in both sets. Wail/yelp medians passed in both sets; hi-lo median passed only development. **Every siren p99 failed the 2 s target in both sets. Held-out false alarms failed the ≤10/hour limit.** The T4 held-out tail also regressed. The complete mechanically checked values are in `out/latency_acceptance.json`; `make -C core acceptance` exits nonzero on unmet numeric targets. No post-holdout tuning was done to make these failures disappear.

## Full regression and timing

Commands actually run:

```sh
make -C core test       # seven unit tests + full development chain + 1M timing + held-out evaluation; exit 0
make -C core sanitize   # seven ASan/UBSan unit binaries; exit 0
make -C core acceptance # explicit requested detection/latency/false-alert gates; exit 2 from make (failed gates)
```

The test target measures and retains the held-out results; its successful exit is runtime/reference correctness. The separate acceptance target is the failed product-performance gate. To reproduce fresh held-out files, remove only that generated scene directory and run the same target; it rebuilds the same predeclared seed set without refreezing thresholds. `freeze_detector.py` refuses to overwrite an existing freeze.

The 1M-call timing probe was rerun **after freezing**. It measures Earshot's detector only, around each call using a host monotonic clock, with precomputed runs of noise/silence/nonfinite input, siren, T3 and T4. Results on this Apple M4:

- **1,000,000 blocks**, p50 **4.000 µs**, p99 **5.000 µs**, worst observed **50.000 µs**.
- Calls over 6 ms: **0**; complete probe elapsed **4.066 s**. Raw native little-endian uint64 durations: `out/safety_bench_ns.bin`; summary: `out/safety_timing.json`.
- No mathematical WCET guarantee, OS benchmark, QNX detector timing or whole-system deadline result is claimed. Host preemption/clock quantization is included. Every new ridge/window loop has a fixed upper bound and uses fixed state/stack storage, with no heap or OS calls in process.

Build flags remain `-std=c11 -O2 -Wall -Wextra -Werror -pedantic`; fast-math builds are rejected. ASan/UBSan passed the expanded clean-latency/provisional tests as well as all limiter, fit, ladder, mixer, pipeline and exact adapter-ABI tests.

## Unchanged audio-chain evidence and limits

The six modules and exact QNX singleton adapter remain implemented. `adapter.c/h` have no diff from the accepted baseline, and the authoritative qnx headers were not edited. The stereo 64-sample raw alignment, one-block equal-power ladder/danger transitions, speech-plus-stereo-residual mixer, cached NAL-R runtime profiles and final limiter are unchanged. The caller still supplies deadline-eligible, warmed-up, source-timestamp inverse-AGC-restored AI output.

Re-running the 10,000 loudness attacks produced peak **0.501187205**, below the -6 dBFS ceiling **0.501187234**, with maximum scalar gain rise **0.100000000 dB/block** and 1,445 injected NaN/Inf fault blocks. Nonfinite blocks become silence with a counter; gain cap and stereo-linked peak limiting remain after fitting. The pipeline's four-block raw-reference positive-gain envelope defaults to 12 dB total gain and 0.1 dB/block rise; zero raw energy suppresses finite AI-only energy. The below-ceiling RAW transparency regression remains exact.

All eight profile/ear analytic NAL-R references and live 16 kHz FIR band responses passed again (worst response error 4.62e-14 dB). All original 44.1 kHz NPZ arrays were read and checked; their C convolution error remains at most 1.49e-08. The independent 4-band demo compressor still has no PyClarity compressor parity claim. Its 20 steady-state I/O points remain in `out/fit_results.json` and `out/compression_curves.png`. FIR group delay when enabled is 6.875 ms; profile changes preserve history without a separately validated profile crossfade.

The actual RAW-only scene render was rerun: `out/talk_with_friend_raw_pipeline.wav`, 480064 frames, 16 kHz stereo float, peak 0.501187205, faults 0. Its source hash is `8fdc52cb7f322b997b1b9aa2a62e2457fd2968ad8b09fecdb4fcf52c6c1c2b14` and output hash `45549f41f733fd7fab781549ebe5653c45363b2841cb83e3aa4861ede6b8f58b`. Difference from unbounded delayed raw is expected because limiting is active.

The original physical limits still apply: safety entry fades for one 6 ms block; raw alignment adds 4 ms even on fallback; opposite-phase AI can cancel some raw waveform; fit/compression alter levels; and output cannot simultaneously exceed an above-ceiling input while obeying the ceiling. Law 3 remains authoritative. This implementation does not prove universal post-limiter danger level ≥ input. The optional horn is only clean-tested and disabled in this evaluation/runtime adapter; 520 Hz alarms remain unimplemented. No real emergency corpus, acoustic SPL, subjective listening, medical/safety validation or QNX process/priority/isolation validation was run here.

## Pasted final output

`make -C core test`, exit 0:

```text
safety fast clean first_siren_s=0.294 first_T3_s=1.152 first_T4_s=0.780
safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_gain_rise_db=0.100000000 faults=1445
fit PASS analytic_and_FIR_max_error_db=0.000000000 bypass=exact FIR_impulse=pass
ladder PASS random_blocks=10000 switches=6222 max_adjacent_jump=0.023233715 threshold=0.040 stale_late_nonfinite=pass
mixer PASS stereo_residual=preserved max_gain_rise_db=1.000000000 mute=exact
pipeline raw-only transparency PASS blocks=1000 max_error=0.000000000
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.050888624 total_gain_cap_and_slew=pass fault_silence=pass
adapter PASS exact_QNX_ABI config_mute_danger_fit_ceiling=pass
clang -I. -std=c11 -O2 -Wall -Wextra -Werror -pedantic tests/bench_safety.c out/libearshot_core.a -lm -o out/bench_safety
../world/.venv/bin/python tests/evaluate.py
evaluation backgrounds alarm_free=66 excluded_danger=134
safety background duration_s=3600 false_events=9 false_alarms_per_hour=9.000 active_s=18.090
safety events processed=100/500
safety events processed=200/500
safety events processed=300/500
safety events processed=400/500
safety events processed=500/500
safety summary {"alarm_free_scene_count": 66, "any_danger_detected": 497, "background_unique_duration_s": 396.0, "classes": {"T3": {"detected": 100, "events": 100, "p50_latency_s": 1.1720682147029404, "p99_latency_s": 2.181375072022765, "rate": 1.0}, "T4": {"detected": 98, "events": 100, "p50_latency_s": 0.7193914198270925, "p99_latency_s": 0.9231195590913774, "rate": 0.98}, "hilo": {"detected": 99, "events": 100, "p50_latency_s": 0.9767134339383841, "p99_latency_s": 4.152292849757174, "rate": 0.99}, "wail": {"detected": 100, "events": 100, "p50_latency_s": 0.576713648298977, "p99_latency_s": 2.7221080679042466, "rate": 1.0}, "yelp": {"detected": 100, "events": 100, "p50_latency_s": 0.7060742452702504, "p99_latency_s": 2.988407728423182, "rate": 1.0}}, "detected_correct_class": 497, "detection_rate": 0.994, "events": 500, "excluded_danger_scene_count": 134, "false_active_s": 18.09, "false_alarms_per_hour": 9, "p50_latency_s_detected_only": 0.7831314903133484, "p99_latency_s_detected_only": 3.4654851571981182}
fit reference PASS profiles_ears=8 max_formula_db=0.000000000 max_live_FIR_db=0.000000000 original_NPZ_convolution_max_error=1.49e-08
compressor PASS steady_state_curves=20 high_level_attenuation_increases=4/4
pipeline RAW WAV frames=480064 peak=0.501187205 faults=0 delayed_raw_max_error=0.306491017 file=out/talk_with_friend_raw_pipeline.wav
evaluation complete elapsed_s=11.947 safety_acceptance_99pct=PASS
./out/bench_safety
safety timing M4 blocks=1000000 p50_us=4.000 p99_us=5.000 worst_observed_us=50.000 over_6ms=0 elapsed_s=4.066 hits=648308
../world/.venv/bin/python tests/evaluate.py --scene-root out/heldout_scenes --seed 20360107 --tag heldout --safety-only --verify-freeze out/detector_freeze.json
evaluation backgrounds alarm_free=66 excluded_danger=0
safety background duration_s=3600 false_events=19 false_alarms_per_hour=19.000 active_s=38.364
safety events processed=100/500
safety events processed=200/500
safety events processed=300/500
safety events processed=400/500
safety events processed=500/500
safety summary {"alarm_free_scene_count": 66, "any_danger_detected": 500, "background_unique_duration_s": 396.0, "classes": {"T3": {"detected": 100, "events": 100, "p50_latency_s": 1.1625684857644023, "p99_latency_s": 2.2431967498722103, "rate": 1.0}, "T4": {"detected": 100, "events": 100, "p50_latency_s": 0.7194578674242178, "p99_latency_s": 6.516199990115097, "rate": 1.0}, "hilo": {"detected": 100, "events": 100, "p50_latency_s": 1.04597868203428, "p99_latency_s": 3.224831153029395, "rate": 1.0}, "wail": {"detected": 100, "events": 100, "p50_latency_s": 0.6114215494685169, "p99_latency_s": 3.025016432605963, "rate": 1.0}, "yelp": {"detected": 100, "events": 100, "p50_latency_s": 0.7008688786832211, "p99_latency_s": 2.87014814139885, "rate": 1.0}}, "detected_correct_class": 500, "detection_rate": 1.0, "events": 500, "excluded_danger_scene_count": 0, "false_active_s": 38.364000000000004, "false_alarms_per_hour": 19, "p50_latency_s_detected_only": 0.7743727738231297, "p99_latency_s_detected_only": 3.224831153029393}
safety evaluation heldout complete elapsed_s=11.521
```

`make -C core sanitize`, exit 0:

```text
../world/.venv/bin/python tests/sanitize.py
safety fast clean first_siren_s=0.294 first_T3_s=1.152 first_T4_s=0.780
safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_gain_rise_db=0.100000000 faults=1445
fit PASS analytic_and_FIR_max_error_db=0.000000000 bypass=exact FIR_impulse=pass
ladder PASS random_blocks=10000 switches=6222 max_adjacent_jump=0.023233715 threshold=0.040 stale_late_nonfinite=pass
mixer PASS stereo_residual=preserved max_gain_rise_db=1.000000000 mute=exact
pipeline raw-only transparency PASS blocks=1000 max_error=0.000000000
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.050888624 total_gain_cap_and_slew=pass fault_silence=pass
adapter PASS exact_QNX_ABI config_mute_danger_fit_ceiling=pass
ASan + UBSan PASS all 7 unit tests
```

`make -C core acceptance`, expected failed gate (make exit 2):

```text
../world/.venv/bin/python tests/check_targets.py
development detection_rate value=0.994 limit=0.99: PASS
development false_alarms_per_hour value=9 limit=10: PASS
development wail_p50_s value=0.576713648298977 limit=1: PASS
development wail_p99_s value=2.7221080679042466 limit=2: FAIL
development yelp_p50_s value=0.7060742452702504 limit=1: PASS
development yelp_p99_s value=2.988407728423182 limit=2: FAIL
development hilo_p50_s value=0.9767134339383841 limit=1: PASS
development hilo_p99_s value=4.152292849757174 limit=2: FAIL
development T3_p50_s value=1.1720682147029404 limit=1.6: PASS
heldout detection_rate value=1.0 limit=0.99: PASS
heldout false_alarms_per_hour value=19 limit=10: FAIL
heldout wail_p50_s value=0.6114215494685169 limit=1: PASS
heldout wail_p99_s value=3.025016432605963 limit=2: FAIL
heldout yelp_p50_s value=0.7008688786832211 limit=1: PASS
heldout yelp_p99_s value=2.87014814139885 limit=2: FAIL
heldout hilo_p50_s value=1.04597868203428 limit=1: FAIL
heldout hilo_p99_s value=3.224831153029395 limit=2: FAIL
heldout T3_p50_s value=1.1625684857644023 limit=1.6: PASS
make: *** [acceptance] Error 1
```
