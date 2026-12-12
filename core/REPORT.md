# Safety false-alert reduction: final frozen result

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../docs/evidence/field/RESULTS.md) and [current commands](../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

**The candidate was retained.** It met this bounded task's requested gates: the sole final held-out run detected **500/500**, produced **10 false alert episodes/hour** (previously 19), and the worst observed detector call over **1,000,000 blocks was 28.000 µs**, below 200 µs. Public `safety_engine.h` ABI and adapter signatures are unchanged. The gain-ratchet fix remains in place. No commits were made by this worker; source work stayed in `core/`.

The trade-off must stay visible: held-out siren p99s are **3.074 s wail, 4.267 s yelp and 3.517 s hi-lo**. CO/T4 p99 remains **6.516 s**. The earlier ≤2 s siren tail-latency goals are still not met; yelp tail latency worsened. This result supports the measured false-alert improvement, not an unconditional fast/reliable danger guarantee.

## Timebox and exact one-score boundary

- Start: `2026-12-11T18:19:53+00:00`; 90-minute deadline: `2026-12-11T19:49:53+00:00`.
- Threshold freeze: `2026-12-11T18:33:45.894828+00:00`.
- Sole final held-out score: `2026-12-11T18:33:46.554624+00:00` → `2026-12-11T18:33:56.853204+00:00`.
- All requested gates met/decision recorded at `2026-12-11T18:35:49.335672+00:00`, after **15.94 minutes**. This report was generated after **21.09 minutes**, within the timebox.
- Held-out scores during this task: **exactly 1**. There was no post-score threshold/source tuning.

The new task protocol is [validation/safety90/protocol.json](validation/safety90/protocol.json); the before-score source freeze is [validation/safety90/final_freeze.json](validation/safety90/final_freeze.json), SHA-256 `f2940ac664115af23713ad7a8977ea906b213fa1b78a6fd5e157cdf1a514a9e8`. It pins the detector, harness, shared library identity, flags, public ABI and development-selection evidence. The result/decision is [validation/safety90/outcome.json](validation/safety90/outcome.json). The previous original freeze is retained separately; it was not rewritten to disguise detector changes.

The held-out set is the previously generated scene/seed holdout from earlier work, reused once in this round as requested. It is **not a new pristine dataset** across the project. During this round tuning used only original development scene audio and non-alarm development audio; held-out examples were not inspected, scored or used for parameter choice before the new freeze. Prior published aggregate 19/hour and 500/500 are historical baselines, not extra scores in this task.

## Detector change

A development-only instrumented copy attributed 33/36 expanded-background false episodes to the short 64-block siren ridge check and 3/36 to the existing long confirmation path. No recording IDs, file names, timestamps, scene labels or held-out exceptions are used by the detector.

The selected ridge rule now requires:

- Short 64-block history: >86% tonal occupancy, >72% adjacent supported transitions and mean clipped local contrast >2.5. It rejects abrupt >95 Hz/frame jumps in this short smooth-sweep path. Intentional hi-lo jumps can still use the separate A–B–A note pattern or the longer path.
- Longer 128-block ridge history: >80% occupancy, >70% supported transitions and contrast >2.3; its prior jump tolerance remains. The 1.536 s confirmation detector, smoke/CO timing templates and 334-block hold were not changed.
- Track age, an upper bound on the number of valid history samples, skips only mathematically impossible tests. Exact rolling counts replace three rescanned hi-lo windows, avoiding 1,320 history reads per block. A unit-test direct-history oracle verifies those counts over initialization and ring wraps. The rolling-count version reproduced the selected unoptimized candidate's development classifications and latencies.

All new work remains fixed-size/bounded C11 with no OS calls or heap allocation in process. The cached counts add 72 private state bytes. `qnx/include/safety_engine.h` matches the initial SHA-256 `889ae2e7d05db52c05f2b80ac0966cb7859d3865428bc46d691e2f672fb859f6`; `adapter.c/h` are unchanged. Callers that build from source rebuild the private core structures normally.

## Development results — used for tuning

The original development pool has 66 alarm-free original eval scenes (396 unique seconds), repeated/cropped to one hour. A separate false-alert stress pool contains **206 original development scenes**: the original 200 eval scenes plus six original demo scenes, with only annotated danger source stems omitted. It is rebuilt from development stems and contains no held-out material. The exact source metadata/kept-stem identities are retained in generated scene JSON and in [validation/safety90/expanded_development.json](validation/safety90/expanded_development.json).

| Development-only check | Saved starting detector | Frozen candidate |
|---|---:|---:|
| Original background false episodes/hour | 9 | **0** |
| Same expanded206 background false episodes/hour | 36 | **3** |
| Original seed20261211 detected events | 497/500 | **498/500** |
| Additional development seed20261212 detected events | not used as a historical baseline | **498/500** |

Four continuity/contrast variants and two follow-up variants were compared **only on development data**. Summaries and code hashes are in [validation/safety90/trials.json](validation/safety90/trials.json) and [validation/safety90/refinement.json](validation/safety90/refinement.json). Trial e was selected for its lower development false rate without losing detections. A further development seed was checked before freezing, rather than choosing thresholds from the final held-out score.

Development latencies below are seconds, detected events only:

| Class | Seed20261211 detected | p50 | p99 | Seed20261212 detected | p99 |
|---|---:|---:|---:|---:|---:|
| wail | 100/100 | 0.658 | 2.764 | 100/100 | 2.266 |
| yelp | 100/100 | 0.874 | 4.159 | 100/100 | 3.996 |
| hilo | 100/100 | 1.101 | 4.186 | 100/100 | 3.841 |
| T3 | 100/100 | 1.172 | 2.181 | 100/100 | 3.589 |
| T4 | 98/100 | 0.719 | 0.923 | 98/100 | 0.933 |

Development misses remain explicit:

- Development seed20261211: event 249, T4, -9.394 dB, `scene_0182_kitchen`, seed 2032252998.
- Development seed20261211: event 457, T4, -5.354 dB, `scene_0062_kitchen`, seed 4277914727.
- Development seed20261212: event 140, T4, -5.960 dB, `scene_0008_kitchen`, seed 3043100498.
- Development seed20261212: event 378, T4, -2.929 dB, `scene_0122_kitchen`, seed 2590905194.

[Observed false-alert comparison](validation/safety90/comparison.html).

No development sirens were missed in either 500-event run. T4's two misses per development run are retained; its recognition logic was not tuned in this task. Records: [development.json](validation/safety90/development.json), [additional_development.json](validation/safety90/additional_development.json).

## Held-out result — scored once after freezing

The final run used the unchanged 66 previously generated six-second kitchen/park scenes, generation seeds900000–900065, with event seed20360107. It contains 100 each of Doppler wail, Doppler yelp, Doppler hi-lo, T3 and T4 at active-event stereo SNRs -10…+10 dB, randomized onsets, background offsets and interaural delay/level offsets. Event construction and detection accounting are unchanged from the prior comparison. A detection requires a new intended-class activation after known onset; pre-onset alerts do not earn credit. Initial provisional admission counts as detection, with confirmation times retained separately.

Across all 300 held-out sirens, aggregate p99 was **3.957 s**. CO/T4 p99 was **6.516 s**.

**500/500 detected; zero misses within the 10 s observation windows. 10 false active episodes/hour, occupying 20.220 seconds including holds.** That is within the requested ≤10/hour and ≥495/500 thresholds, without losing held-out detections relative to the previous500/500.

**Held-out before/after.** Each latency cell is **p50 / p90 / p99 in seconds**, computed from the saved per-event detections using the same linear quantile interpolation as the original summaries. No detector rerun was performed.

| Held-out metric | Before retuning | After — shipping detector |
|---|---:|---:|
| Detection | 500/500 | 500/500 |
| False alerts/hour | 19 | 10 |
| wail latency | 0.611 / 1.356 / 3.025 | 0.644 / 1.436 / 3.074 |
| yelp latency | 0.701 / 1.826 / 2.870 | 0.922 / 2.153 / 4.267 |
| hilo latency | 1.046 / 2.083 / 3.225 | 1.115 / 2.488 / 3.517 |
| T3 latency | 1.163 / 1.357 / 2.243 | 1.163 / 1.357 / 2.243 |
| T4 latency | 0.719 / 0.732 / 6.516 | 0.719 / 0.732 / 6.516 |

These quantiles exclude misses; there are no misses in this final held-out run. CO/T4's long tail still reflects events that wait for the next cycle. The result is not presented as having fixed that separate latency problem. Exact final events and false episodes: [validation/safety90/final_heldout.json](validation/safety90/final_heldout.json). The entire final score is pasted below.

Each one-hour test concatenates/repeats its finite source pool and crops to3600 s. The held-out pool contains only396 unique seconds, so **10/hour is an observed playback count, not an independent hour of new recordings or a guaranteed future false-alert rate**. Development/held-out scenes share source recordings, HRTFs and synthesis family: this is scene/seed separation, not a speaker/asset/synthesis-family holdout. No new real-emergency corpus or clinical validation is claimed.

## Detector timing and regression evidence

Apple M4 host; clang flags `-std=c11 -O2 -Wall -Wextra -Werror -pedantic`. The existing probe clocked only `safety_state_process`, with precomputed noise/silence/nonfinite, siren, T3 and T4 inputs, across1,000,000 consecutive calls:

- p50 **4.000 µs**, p99 **5.000 µs**, **worst observed 28.000 µs**.
- Zero calls over200 µs (and zero over6 ms); probe elapsed 3.846 s.
- This measured source/binary is the frozen final candidate. It is a host wall-clock measurement including possible preemption and clock quantization, **not a mathematical WCET proof or QNX/whole-system deadline guarantee**. Raw native uint64 nanoseconds remain at `out/safety90/candidate_bench_ns.bin`; summary is [validation/safety90/timing.json](validation/safety90/timing.json).

All seven unit tests, the direct-history cache invariant, and ASan/UBSan passed. The existing real-AI gain-ratchet regressions also passed: all five presets × four profiles ×10,000 blocks, no phantom below-ceiling limiter reduction and immediate silence recovery. The gain fix is not reverted or altered by this detector work; see [GAIN_FIX_REPORT.md](GAIN_FIX_REPORT.md).

Held-out scoring is deliberately **not automatic** on future `make test` runs. `make -C core heldout` now verifies the recorded frozen result/source hashes via `tests/heldout_evidence.py`; it does not read held-out audio or execute a new score. The final-score harness refuses a second `--final-heldout` call. Cached-evidence verification was exercised and the protocol score count remained one. Unit/development/AI test targets still execute normally. Broader earlier latency acceptance is still failed; do not infer that its limits passed merely because this task's three gates did.

## Pasted actual output

Unit/AI commands: `make -C core unit ai-regression` (completed successfully). Relevant output:

```text
safety fast clean first_siren_s=0.336 first_T3_s=1.152 first_T4_s=0.780
safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass
limiter release PASS overload_release=next_quiet_block quiet_blocks=500 silence_to_speech=immediate
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_command_gain_rise_db=0.100000000 faults=1445
fit PASS analytic_and_FIR_max_error_db=0.000000000 bypass=exact FIR_impulse=pass
ladder PASS random_blocks=10000 switches=6222 max_adjacent_jump=0.023233715 threshold=0.040 stale_late_nonfinite=pass
mixer PASS stereo_residual=preserved max_gain_rise_db=1.000000000 mute=exact
pipeline raw-only transparency PASS blocks=1000 max_error=0.000000000
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.085337810 current_peak_limiter=pass fault_silence=pass
adapter PASS exact_QNX_ABI config_mute_danger_fit_ceiling=pass
AI real-output regression PASS cases=20 blocks_per_case=10000 max_rms_error_db=3.03888808e-07 max_gr_db=0
```

Sanitizer command: `make -C core sanitize` (completed successfully):

```text
../world/.venv/bin/python tests/sanitize.py
safety fast clean first_siren_s=0.336 first_T3_s=1.152 first_T4_s=0.780
safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass
limiter release PASS overload_release=next_quiet_block quiet_blocks=500 silence_to_speech=immediate
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_command_gain_rise_db=0.100000000 faults=1445
fit PASS analytic_and_FIR_max_error_db=0.000000000 bypass=exact FIR_impulse=pass
ladder PASS random_blocks=10000 switches=6222 max_adjacent_jump=0.023233715 threshold=0.040 stale_late_nonfinite=pass
mixer PASS stereo_residual=preserved max_gain_rise_db=1.000000000 mute=exact
pipeline raw-only transparency PASS blocks=1000 max_error=0.000000000
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.085337810 current_peak_limiter=pass fault_silence=pass
adapter PASS exact_QNX_ABI config_mute_danger_fit_ceiling=pass
ASan + UBSan PASS all 7 unit tests
```

The one and only final held-out run:

```text
evaluation backgrounds alarm_free=66 excluded_danger=0
safety background duration_s=3600 false_events=10 false_alarms_per_hour=10.000 active_s=20.220
safety events processed=100/500
safety events processed=200/500
safety events processed=300/500
safety events processed=400/500
safety events processed=500/500
safety summary {"alarm_free_scene_count": 66, "any_danger_detected": 500, "background_unique_duration_s": 396.0, "classes": {"T3": {"detected": 100, "events": 100, "p50_latency_s": 1.1625684857644023, "p99_latency_s": 2.2431967498722103, "rate": 1.0}, "T4": {"detected": 100, "events": 100, "p50_latency_s": 0.7194578674242178, "p99_latency_s": 6.516199990115097, "rate": 1.0}, "hilo": {"detected": 100, "events": 100, "p50_latency_s": 1.1153924910533468, "p99_latency_s": 3.5169672794740796, "rate": 1.0}, "wail": {"detected": 100, "events": 100, "p50_latency_s": 0.6439496143255707, "p99_latency_s": 3.073577147161994, "rate": 1.0}, "yelp": {"detected": 100, "events": 100, "p50_latency_s": 0.9221170272333381, "p99_latency_s": 4.266511320721598, "rate": 1.0}}, "detected_correct_class": 500, "detection_rate": 1.0, "events": 500, "excluded_danger_scene_count": 0, "false_active_s": 20.22, "false_alarms_per_hour": 10, "p50_latency_s_detected_only": 0.9459179472792558, "p99_latency_s_detected_only": 3.995421478273398}
safety evaluation final_heldout complete elapsed_s=10.298
```

Timing:

```text
safety timing M4 blocks=1000000 p50_us=4.000 p99_us=5.000 worst_observed_us=28.000 over_6ms=0 elapsed_s=3.846 hits=644648
```

The immediately preceding report is archived at [validation/safety90/previous_REPORT.md](validation/safety90/previous_REPORT.md). Its19/hour and previous timing numbers describe the saved older detector; the separate development/held-out measurements above are the current result.
