# Integrated AI/mixer gain-ratchet fix

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../../../docs/evidence/field/RESULTS.md) and [current commands](../../../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

**Fixed and reproduced on the Mac with real restored BIG/last PyTorch output.** All five presets × all four fitting profiles passed **10,000 AI-mode blocks each** through the exact public QNX adapter ABI. Maximum block-RMS error against the intended mix/fitting reference: **3.04e-07 dB**, below the requested 3 dB tolerance; gain reduction was **zero throughout every below-ceiling case**. All 20 configurations resumed on the first expected speech block after silence. No commits; changes confined to `core/`; no adapter ABI changes.

## Reproduction and cause

Read the integration evidence `bridge/out/real-smoke/{in,out}.wav`, its summary and `qnx/logs/real-smoke.log`: BIG, café +6/−20, normal fit, output roughly -147 dBFS with ~118 dB reported reduction in the supplied summary. The host reproduction uses the checked `models/ref_vectors/big-last/input.f32` and timestamp-inverse-AGC-restored `output.f32` (manifest: `models/ref_vectors/big-last/manifest.json`). Stereo planar input is converted to interleaved samples; AI already has its 64-sample delay, and raw is aligned by the live pipeline. Data is repeated for 10,000 blocks with exactly +6/−20 controls. It is reference-output replay, not a new neural inference run or a QNX rerun.

To separate the bug from genuine limiting, both input and AI were scaled by 0.001. Expected peak was only **0.001274587**, far below 0.501187234. Yet the old pipeline's block 500 output was **-157.209 dBFS**, against **-80.717 dBFS** intended, with **76.492 dB** phantom gain reduction. By block 10,000 reported reduction was **1107.878 dB**. Evidence: [validation/ai_ratchet_before.json](../ai_ratchet_before.json).

The prior RAW-only regression missed the AI/mixer case. `last_total_db` fed a changing fitted/raw peak ratio back into a limiter that also retained its previous attenuation. When the ratio fell, the retained limiter state pulled the next aggregate allowance downward; later increases imposed still more attenuation. This was signal-dependent normalization being mistaken for a gain command. The earlier clamp of negative ratios covered plain RAW but did not fix that feedback loop.

## Change and exact gain policy

- Deleted the raw-reference/ratio/`last_total_db` gain-control loop and its state from `Pipeline`. The intended class mix and fitting output now go to `limiter_process(..., requested_db=0)` every block. Intentional fitting gain is preserved; source-relative normalization and source-energy gating no longer suppress valid AI output or filter tails.
- Split limiter **commanded gain** from **current peak attenuation**. Requested amplification is capped/slew-limited in `command_gain_db`; current effective gain is `min(command_gain_db, 20*log10(ceiling/current_peak))`. Reported limiter reduction is their difference. In the pipeline, the command is unity, so reduction is zero whenever the current fitted block is below ceiling.
- Peak attenuation releases on the very next block whose current peak permits it. A loud block cannot poison the gain state of subsequent quiet audio or silence. NaN/Inf fault blocks still become silence and increment the fault count; the final downward-rounded float ceiling remains enforced.

This explicitly changes the old gain-slew interpretation: **the 0.1 dB/block bound applies to commanded amplification, not the release of emergency peak attenuation**. The latter must recover immediately to meet the requested current-signal behavior. Mixer targets remain bounded to +12 dB and have their own 0.5 dB/block slew. The removed 12 dB raw-relative aggregate envelope is not claimed as a surviving protection; fitting gain is intentional and the final hard ceiling is authoritative. QNX signatures, structs and exported adapter entry points are unchanged; `adapter.c/h` have no diff.

## Regressions actually run

`tests/ai_gain_regression.py` calls the real singleton adapter, not a simplified substitute. It reads and verifies both reference arrays against the model manifest hashes. The numerical oracle independently constructs the 64-sample-delayed stereo residual, per-sample control slew and first-block equal-power ladder transition in NumPy. For enabled profiles, SciPy applies each prescribed per-ear FIR; the FIR itself is already separately tested against the hearing reference. Quiet test levels keep the compressor below threshold, so no unrelated compression is incorrectly called a limiter failure.

Presets are the integration values from `qnx/src/common.c` / `phone/PROTOCOL.md`: café +6/−20, street +3/−24, focus +8/−60, home +4/−6, raw 0/0. The adapter's existing -60 dB numeric behavior is retained. Each is tested in BIG mode with normal, mild, moderate and sloping_hf fitting for 10,000 blocks (200,000 blocks total), including startup control ramps. Expected peaks stay below the ceiling in every case.

After each case, 100 silent blocks are followed by 20 real-reference blocks without restarting or reconfiguring the pipeline. Resume is compared with the intended waveform including the unavoidable 64-sample alignment and FIR delay. **All 20 cases produce signal in resumed block 0**, exactly when the oracle does, with zero gain reduction. Worst resume RMS error is **3.71e-07 dB**. This measures recovery relative to the intended DSP delay, not zero physical latency.

| Preset | Fit | Worst 10k-block RMS error, dB | Max reduction, dB | Resume RMS error, dB |
|---|---|---:|---:|---:|
| cafe | normal | 1.39e-07 | 0 | 5.74e-08 |
| cafe | mild | 1.91e-07 | 0 | 6.66e-08 |
| cafe | moderate | 1.97e-07 | 0 | 1.29e-07 |
| cafe | sloping_hf | 2.37e-07 | 0 | 1.08e-07 |
| street | normal | 1.39e-07 | 0 | 6.85e-08 |
| street | mild | 2.14e-07 | 0 | 1.56e-07 |
| street | moderate | 1.94e-07 | 0 | 7.83e-08 |
| street | sloping_hf | 2.06e-07 | 0 | 6.1e-08 |
| focus | normal | 1.53e-07 | 0 | 3.49e-07 |
| focus | mild | 1.88e-07 | 0 | 3.45e-07 |
| focus | moderate | 3.04e-07 | 0 | 3.71e-07 |
| focus | sloping_hf | 2.44e-07 | 0 | 3.46e-07 |
| home | normal | 1.39e-07 | 0 | 4.9e-08 |
| home | mild | 2.37e-07 | 0 | 5.21e-08 |
| home | moderate | 2.16e-07 | 0 | 6.5e-08 |
| home | sloping_hf | 2.65e-07 | 0 | 9.41e-08 |
| raw | normal | 3.45e-08 | 0 | 0 |
| raw | mild | 1.63e-07 | 0 | 4.98e-08 |
| raw | moderate | 1.21e-07 | 0 | 1.11e-07 |
| raw | sloping_hf | 1.44e-07 | 0 | 2.34e-07 |

The standalone limiter test additionally injects a +40 dB block followed directly by 500 quiet blocks: the **first quiet block is transparent**, with zero reduction; no waiting for a slow release is allowed. It separately checks overload → silence → speech. All 10,000 random ceiling/NaN/Inf attacks and requested-gain slew checks still pass. [validation/ai_gain_regression.json](../ai_gain_regression.json) retains complete results and source hashes.

## Native-level real AI audio

A second 10,000-block render uses the real references at their native level with +6/−20 and normal fit. The independent current-peak-limited reference matches the actual output within **5.95e-08 absolute sample error** and **5.85e-07 dB reduction error**. There are **1010 genuinely over-ceiling blocks**, so real limiting is exercised rather than disabled.

- Block 500 output: **-20.717 dBFS**, reduction **0.0 dB**.
- First / last 1,000-block RMS: **-21.653 / -21.342 dBFS**; no decay toward silence.
- Stored peak: **0.501187205**, within the -6 dBFS ceiling.
- Output: `out/big_real_ai_cafe_fixed.wav`, 60 s float stereo 16 kHz. Native replay statistics: [validation/ai_native_render.json](../ai_native_render.json). It repeats the 12 s real model reference five times; it is not new perceptual validation.

## Verification and detector freeze

Commands completed successfully:

```sh
make -C core test           # all seven unit tests, reference DSP checks, 1M timing, frozen held-out replay, new AI regression
make -C core sanitize       # all seven ASan/UBSan tests
make -C core ai-regression  # 20 × 10,000 blocks plus all silence-resume checks
```

The original safety detector, thresholds, data-generator code and adapter are unchanged. The original freeze JSON is retained byte-for-byte. Because it also recorded unrelated output-chain files, `validation/pipeline_fix_scope.json` records the explicit authorized non-detector changes and their exact hashes; `tests/verify_freeze.py` permits only that narrow list and still rejects any safety/common-math/world/host-entry-point change. It does not refreeze thresholds or retune against held-out data. The source guard also audits its own helper hash. This keeps the full test target reproducible after an output-chain repair instead of silently dropping frozen-data validation.

The detector's previously failed latency/false-alert acceptance remains failed; this gain fix does not turn those product-performance gates into passes. No QNX integration rerun was performed by this core-only worker; rebuild the guest with these sources and use the existing integrated test to verify it there.

Actual regression output (from the successful full test run):

```text
limiter release PASS overload_release=next_quiet_block quiet_blocks=500 silence_to_speech=immediate
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_command_gain_rise_db=0.100000000 faults=1445
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.085337810 current_peak_limiter=pass fault_silence=pass
AI real-output regression PASS cases=20 blocks_per_case=10000 max_rms_error_db=3.03888808e-07 max_gr_db=0
```

Actual sanitizer completion:

```text
ASan + UBSan PASS all 7 unit tests
```


---

# Earshot core: faster provisional admission and frozen held-out evaluation

**The new Law 2 acceptance targets are not met. Use the held-out numbers for public claims.** The frozen detector opened on all **500/500 held-out events**, but generated **19 false alert episodes/hour** (limit 10). Held-out siren p99 latency is **2.870–3.225 s** (limit 2 s); hi-lo median is **1.046 s** (limit 1 s). T3 median improved to **1.163 s**. T4 median stayed at **0.719 s**, but its held-out p99 is **6.516 s** because three first cycles were missed. The evidence does not support making a fast, reliable danger guarantee the video centrepiece.

Work stayed in `core/`; no commits. The adapter's exported ABI and configuration behavior are unchanged. All seven C unit tests, full development/held-out measurement runs, ASan/UBSan tests and the 1M-block timing completed. **`make acceptance` deliberately fails** on the unmet targets; a passing runtime/unit test run does not mean Law 2 acceptance passed.

## What changed

The original loudest-peak detector required a 1.536 s history and could ignore a weak siren under a louder talker. A new bounded provisional path follows up to **12 locally prominent spectral ridges**, retaining 128 blocks per track. It evaluates 64/128-block coherent trajectories, fits a short slow glide, and checks an A–B–A two-note alternation for hi-lo. Continuity, modulation range, variation and local spectral contrast reject many fragmented speech peaks. The two-note check uses three note windows rather than admitting any single musical note change. The longer pitch history remains an independent confirmation path; its direction-change check was tightened from 45 to 16. No FFT/library/OS dependency was added.

For T3, a separate provisional timing window checks the first pulse, its gap, and the first part of the **second** pulse. It can open during that second beep rather than waiting for all three beeps and the long pause. The original full T3 template remains a confirmation check. T4's four-pulse template and thresholds were not changed.

Provisional cues open the exact same raw danger path returned by `safety_process()`. `Safety.provisional` and `confirmed_class` distinguish the internal states; the unchanged integer QNX ABI does not expose confidence separately. A full cue marks the class confirmed; otherwise admission is provisional, and it expires **334 blocks (2.004 s) after the last supporting cue**. Repeated fast cues refresh the hold. Confirmation is additional DSP support, not ground-truth certainty. Unit tests now assert clean first admissions ≤1.0 s for the siren, ≤1.6 s for T3 and ≤0.95 s for T4, and verify the first siren/T3 admission is provisional.

The final held-out run opened provisionally first for **399 events**. At least one intended-class long confirmation occurred within the 10 s window for **499/500 events**; initial admission metrics below include provisional events. This is intentionally not presented as 500 confirmed danger classifications.

## Development / held-out protocol and freeze

Development data is the original 500-event seed **20261211** and all 66 alarm-free kitchen/park eval scenes previously used in tuning. Every one of those backgrounds had already been exposed, so none was relabeled held-out.

The detector and harness were frozen at **2026-12-11T18:01:40.876132+00:00**, before fresh held-out generation or measurement. The source/flags/generator hashes and predeclared seed ranges are in `out/detector_freeze.json`, SHA-256 `5f3ecb051519e2dd39e64d90cbe6add42a154d619c2919957ed04c381b6ae8da`. Evaluation checks every frozen source before and after a held-out run. The exact loaded bridge hash is recorded in both event files; both runs used `4289e924bbd3d734a4e60d50346ebc1f34b36c5cb1ab3d70155f49961f947487`. No detector threshold or source change was made after observing the held-out results.

Portable evidence copies are retained under `core/validation/`, including the freeze, both event records, acceptance results and final logs. A fresh checkout can restore the byte-identical freeze with `mkdir -p core/out` followed by `cp core/validation/freeze.json core/out/detector_freeze.json` before running the targets. This restores the existing freeze; it does not create a new one.

[Interactive development/held-out comparison](../comparison.html).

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

- **1,000,000 blocks**, p50 **4.000 µs**, p99 **6.000 µs**, worst observed **670.000 µs**.
- Calls over 6 ms: **0**; complete probe elapsed **4.077 s**. Raw native little-endian uint64 durations: `out/safety_bench_ns.bin`; summary: `out/safety_timing.json`.
- No mathematical WCET guarantee, OS benchmark, QNX detector timing or whole-system deadline result is claimed. Host preemption/clock quantization is included. Every new ridge/window loop has a fixed upper bound and uses fixed state/stack storage, with no heap or OS calls in process.

Build flags remain `-std=c11 -O2 -Wall -Wextra -Werror -pedantic`; fast-math builds are rejected. ASan/UBSan passed the expanded clean-latency/provisional tests as well as all limiter, fit, ladder, mixer, pipeline and exact adapter-ABI tests.

## Audio-chain reference evidence and limits

The six modules and exact QNX singleton adapter remain implemented. `adapter.c/h` have no diff from the accepted baseline, and the authoritative qnx headers were not edited. The stereo 64-sample raw alignment, one-block equal-power ladder/danger transitions, speech-plus-stereo-residual mixer, cached NAL-R runtime profiles are unchanged. The integrated limiter/gain policy is corrected as described in the gain-fix report above. The caller still supplies deadline-eligible, warmed-up, source-timestamp inverse-AGC-restored AI output.

Re-running the 10,000 loudness attacks produced peak **0.501187205**, below the -6 dBFS ceiling **0.501187234**, with maximum commanded-gain rise **0.100000000 dB/block** and 1,445 injected NaN/Inf fault blocks. Nonfinite blocks become silence with a counter; gain cap and stereo-linked peak limiting remain after fitting. The former raw-relative gain envelope was removed by the integrated gain-ratchet fix documented above. Current fitted peaks alone drive attenuation; commanded gain is capped/slew-limited separately from immediate peak release. The below-ceiling RAW transparency regression remains exact.

All eight profile/ear analytic NAL-R references and live 16 kHz FIR band responses passed again (worst response error 4.62e-14 dB). All original 44.1 kHz NPZ arrays were read and checked; their C convolution error remains at most 1.49e-08. The independent 4-band demo compressor still has no PyClarity compressor parity claim. Its 20 steady-state I/O points remain in `out/fit_results.json` and `out/compression_curves.png`. FIR group delay when enabled is 6.875 ms; profile changes preserve history without a separately validated profile crossfade.

The actual RAW-only scene render was rerun: `out/talk_with_friend_raw_pipeline.wav`, 480064 frames, 16 kHz stereo float, peak 0.501187205, faults 0. Its source hash is `8fdc52cb7f322b997b1b9aa2a62e2457fd2968ad8b09fecdb4fcf52c6c1c2b14` and output hash `fe664e40db623034ac39604e090a6dfe967d080a619ed63f3ed1b32c4aa6da85`. Difference from unbounded delayed raw is expected because limiting is active.

The original physical limits still apply: safety entry fades for one 6 ms block; raw alignment adds 4 ms even on fallback; opposite-phase AI can cancel some raw waveform; fit/compression alter levels; and output cannot simultaneously exceed an above-ceiling input while obeying the ceiling. Law 3 remains authoritative. This implementation does not prove universal post-limiter danger level ≥ input. The optional horn is only clean-tested and disabled in this evaluation/runtime adapter; 520 Hz alarms remain unimplemented. No real emergency corpus, acoustic SPL, subjective listening, medical/safety validation or QNX process/priority/isolation validation was run here.

## Pasted final output

`make -C core test`, exit 0:

```text
safety fast clean first_siren_s=0.294 first_T3_s=1.152 first_T4_s=0.780
safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass
limiter release PASS overload_release=next_quiet_block quiet_blocks=500 silence_to_speech=immediate
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_command_gain_rise_db=0.100000000 faults=1445
fit PASS analytic_and_FIR_max_error_db=0.000000000 bypass=exact FIR_impulse=pass
ladder PASS random_blocks=10000 switches=6222 max_adjacent_jump=0.023233715 threshold=0.040 stale_late_nonfinite=pass
mixer PASS stereo_residual=preserved max_gain_rise_db=1.000000000 mute=exact
pipeline raw-only transparency PASS blocks=1000 max_error=0.000000000
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.085337810 current_peak_limiter=pass fault_silence=pass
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
evaluation complete elapsed_s=11.819 safety_acceptance_99pct=PASS
./out/bench_safety
safety timing M4 blocks=1000000 p50_us=4.000 p99_us=6.000 worst_observed_us=670.000 over_6ms=0 elapsed_s=4.077 hits=648308
../world/.venv/bin/python tests/make_heldout.py
freeze: detector thresholds/data unchanged; audited output-chain revision: core/Makefile, core/limiter.c, core/limiter.h, core/pipeline.c, core/pipeline.h, core/tests/evaluate.py, core/tests/make_heldout.py
heldout generation 1/66 seed=900000 recipe=kitchen
heldout generation 2/66 seed=900001 recipe=park
heldout generation 3/66 seed=900002 recipe=kitchen
heldout generation 4/66 seed=900003 recipe=park
heldout generation 5/66 seed=900004 recipe=kitchen
heldout generation 6/66 seed=900005 recipe=park
heldout generation 7/66 seed=900006 recipe=kitchen
heldout generation 8/66 seed=900007 recipe=park
heldout generation 9/66 seed=900008 recipe=kitchen
heldout generation 10/66 seed=900009 recipe=park
heldout generation 11/66 seed=900010 recipe=kitchen
heldout generation 12/66 seed=900011 recipe=park
heldout generation 13/66 seed=900012 recipe=kitchen
heldout generation 14/66 seed=900013 recipe=park
heldout generation 15/66 seed=900014 recipe=kitchen
heldout generation 16/66 seed=900015 recipe=park
heldout generation 17/66 seed=900016 recipe=kitchen
heldout generation 18/66 seed=900017 recipe=park
heldout generation 19/66 seed=900018 recipe=kitchen
heldout generation 20/66 seed=900019 recipe=park
heldout generation 21/66 seed=900020 recipe=kitchen
heldout generation 22/66 seed=900021 recipe=park
heldout generation 23/66 seed=900022 recipe=kitchen
heldout generation 24/66 seed=900023 recipe=park
heldout generation 25/66 seed=900024 recipe=kitchen
heldout generation 26/66 seed=900025 recipe=park
heldout generation 27/66 seed=900026 recipe=kitchen
heldout generation 28/66 seed=900027 recipe=park
heldout generation 29/66 seed=900028 recipe=kitchen
heldout generation 30/66 seed=900029 recipe=park
heldout generation 31/66 seed=900030 recipe=kitchen
heldout generation 32/66 seed=900031 recipe=park
heldout generation 33/66 seed=900032 recipe=kitchen
heldout generation 34/66 seed=900033 recipe=park
heldout generation 35/66 seed=900034 recipe=kitchen
heldout generation 36/66 seed=900035 recipe=park
heldout generation 37/66 seed=900036 recipe=kitchen
heldout generation 38/66 seed=900037 recipe=park
heldout generation 39/66 seed=900038 recipe=kitchen
heldout generation 40/66 seed=900039 recipe=park
heldout generation 41/66 seed=900040 recipe=kitchen
heldout generation 42/66 seed=900041 recipe=park
heldout generation 43/66 seed=900042 recipe=kitchen
heldout generation 44/66 seed=900043 recipe=park
heldout generation 45/66 seed=900044 recipe=kitchen
heldout generation 46/66 seed=900045 recipe=park
heldout generation 47/66 seed=900046 recipe=kitchen
heldout generation 48/66 seed=900047 recipe=park
heldout generation 49/66 seed=900048 recipe=kitchen
heldout generation 50/66 seed=900049 recipe=park
heldout generation 51/66 seed=900050 recipe=kitchen
heldout generation 52/66 seed=900051 recipe=park
heldout generation 53/66 seed=900052 recipe=kitchen
heldout generation 54/66 seed=900053 recipe=park
heldout generation 55/66 seed=900054 recipe=kitchen
heldout generation 56/66 seed=900055 recipe=park
heldout generation 57/66 seed=900056 recipe=kitchen
heldout generation 58/66 seed=900057 recipe=park
heldout generation 59/66 seed=900058 recipe=kitchen
heldout generation 60/66 seed=900059 recipe=park
heldout generation 61/66 seed=900060 recipe=kitchen
heldout generation 62/66 seed=900061 recipe=park
heldout generation 63/66 seed=900062 recipe=kitchen
heldout generation 64/66 seed=900063 recipe=park
heldout generation 65/66 seed=900064 recipe=kitchen
heldout generation 66/66 seed=900065 recipe=park
../world/.venv/bin/python tests/evaluate.py --scene-root out/heldout_scenes --seed 20360107 --tag heldout --safety-only --verify-freeze out/detector_freeze.json
freeze: detector thresholds/data unchanged; audited output-chain revision: core/Makefile, core/limiter.c, core/limiter.h, core/pipeline.c, core/pipeline.h, core/tests/evaluate.py, core/tests/make_heldout.py
evaluation backgrounds alarm_free=66 excluded_danger=0
safety background duration_s=3600 false_events=19 false_alarms_per_hour=19.000 active_s=38.364
safety events processed=100/500
safety events processed=200/500
safety events processed=300/500
safety events processed=400/500
safety events processed=500/500
safety summary {"alarm_free_scene_count": 66, "any_danger_detected": 500, "background_unique_duration_s": 396.0, "classes": {"T3": {"detected": 100, "events": 100, "p50_latency_s": 1.1625684857644023, "p99_latency_s": 2.2431967498722103, "rate": 1.0}, "T4": {"detected": 100, "events": 100, "p50_latency_s": 0.7194578674242178, "p99_latency_s": 6.516199990115097, "rate": 1.0}, "hilo": {"detected": 100, "events": 100, "p50_latency_s": 1.04597868203428, "p99_latency_s": 3.224831153029395, "rate": 1.0}, "wail": {"detected": 100, "events": 100, "p50_latency_s": 0.6114215494685169, "p99_latency_s": 3.025016432605963, "rate": 1.0}, "yelp": {"detected": 100, "events": 100, "p50_latency_s": 0.7008688786832211, "p99_latency_s": 2.87014814139885, "rate": 1.0}}, "detected_correct_class": 500, "detection_rate": 1.0, "events": 500, "excluded_danger_scene_count": 0, "false_active_s": 38.364000000000004, "false_alarms_per_hour": 19, "p50_latency_s_detected_only": 0.7743727738231297, "p99_latency_s_detected_only": 3.224831153029393}
freeze: detector thresholds/data unchanged; audited output-chain revision: core/Makefile, core/limiter.c, core/limiter.h, core/pipeline.c, core/pipeline.h, core/tests/evaluate.py, core/tests/make_heldout.py
safety evaluation heldout complete elapsed_s=11.444
../world/.venv/bin/python tests/ai_gain_regression.py
{"preset": "cafe", "profile": "normal", "blocks": 10000, "max_abs_block_rms_error_db": 1.3904209467548705e-07, "max_gr_db": 0.0, "expected_peak": 0.0012745865811287, "last_1000_rms_dbfs": -79.46673851451716, "silence_resume_max_rms_error_db": 5.7370915071748946e-08, "first_resume_signal_block": 0}
{"preset": "cafe", "profile": "mild", "blocks": 10000, "max_abs_block_rms_error_db": 1.909307976604616e-07, "max_gr_db": 0.0, "expected_peak": 0.006064279019260085, "last_1000_rms_dbfs": -68.19670379541856, "silence_resume_max_rms_error_db": 6.66272320600523e-08, "first_resume_signal_block": 0}
{"preset": "cafe", "profile": "moderate", "blocks": 10000, "max_abs_block_rms_error_db": 1.9654408407245195e-07, "max_gr_db": 0.0, "expected_peak": 0.0120207220311288, "last_1000_rms_dbfs": -61.40679136654062, "silence_resume_max_rms_error_db": 1.2928192824252373e-07, "first_resume_signal_block": 0}
{"preset": "cafe", "profile": "sloping_hf", "blocks": 10000, "max_abs_block_rms_error_db": 2.3679846352450627e-07, "max_gr_db": 0.0, "expected_peak": 0.013286581284930692, "last_1000_rms_dbfs": -61.511828563638176, "silence_resume_max_rms_error_db": 1.0843311662725315e-07, "first_resume_signal_block": 0}
{"preset": "street", "profile": "normal", "blocks": 10000, "max_abs_block_rms_error_db": 1.3904209467548705e-07, "max_gr_db": 0.0, "expected_peak": 0.0009016197329308799, "last_1000_rms_dbfs": -82.4709625306579, "silence_resume_max_rms_error_db": 6.846065578426967e-08, "first_resume_signal_block": 0}
{"preset": "street", "profile": "mild", "blocks": 10000, "max_abs_block_rms_error_db": 2.1379418983673097e-07, "max_gr_db": 0.0, "expected_peak": 0.0042909218062534785, "last_1000_rms_dbfs": -71.20276389051976, "silence_resume_max_rms_error_db": 1.559852836160163e-07, "first_resume_signal_block": 0}
{"preset": "street", "profile": "moderate", "blocks": 10000, "max_abs_block_rms_error_db": 1.9368055275938128e-07, "max_gr_db": 0.0, "expected_peak": 0.008513973897591915, "last_1000_rms_dbfs": -64.40858548468913, "silence_resume_max_rms_error_db": 7.829741110093522e-08, "first_resume_signal_block": 0}
{"preset": "street", "profile": "sloping_hf", "blocks": 10000, "max_abs_block_rms_error_db": 2.0598380448352318e-07, "max_gr_db": 0.0, "expected_peak": 0.009410883387428619, "last_1000_rms_dbfs": -64.51138173341357, "silence_resume_max_rms_error_db": 6.104045685462692e-08, "first_resume_signal_block": 0}
{"preset": "focus", "profile": "normal", "blocks": 10000, "max_abs_block_rms_error_db": 1.5296931865953044e-07, "max_gr_db": 0.0, "expected_peak": 0.001592954336568804, "last_1000_rms_dbfs": -77.49526732464173, "silence_resume_max_rms_error_db": 3.485492068486336e-07, "first_resume_signal_block": 0}
{"preset": "focus", "profile": "mild", "blocks": 10000, "max_abs_block_rms_error_db": 1.8822165010793643e-07, "max_gr_db": 0.0, "expected_peak": 0.007597829544374344, "last_1000_rms_dbfs": -66.24424002139834, "silence_resume_max_rms_error_db": 3.448321431315549e-07, "first_resume_signal_block": 0}
{"preset": "focus", "profile": "moderate", "blocks": 10000, "max_abs_block_rms_error_db": 3.0388880816045024e-07, "max_gr_db": 0.0, "expected_peak": 0.015197341851434485, "last_1000_rms_dbfs": -59.41511093648977, "silence_resume_max_rms_error_db": 3.712781072806267e-07, "first_resume_signal_block": 0}
{"preset": "focus", "profile": "sloping_hf", "blocks": 10000, "max_abs_block_rms_error_db": 2.437697948820997e-07, "max_gr_db": 0.0, "expected_peak": 0.016803127146373716, "last_1000_rms_dbfs": -59.49984915742101, "silence_resume_max_rms_error_db": 3.455700561229095e-07, "first_resume_signal_block": 0}
{"preset": "home", "profile": "normal", "blocks": 10000, "max_abs_block_rms_error_db": 1.3904209467548705e-07, "max_gr_db": 0.0, "expected_peak": 0.0010863814914755631, "last_1000_rms_dbfs": -80.96039651573777, "silence_resume_max_rms_error_db": 4.898150917461802e-08, "first_resume_signal_block": 0}
{"preset": "home", "profile": "mild", "blocks": 10000, "max_abs_block_rms_error_db": 2.374688118872697e-07, "max_gr_db": 0.0, "expected_peak": 0.005262786897332009, "last_1000_rms_dbfs": -69.6724206444547, "silence_resume_max_rms_error_db": 5.212250693712007e-08, "first_resume_signal_block": 0}
{"preset": "home", "profile": "moderate", "blocks": 10000, "max_abs_block_rms_error_db": 2.164779711022699e-07, "max_gr_db": 0.0, "expected_peak": 0.009613437975596573, "last_1000_rms_dbfs": -63.06840395911435, "silence_resume_max_rms_error_db": 6.495424398059668e-08, "first_resume_signal_block": 0}
{"preset": "home", "profile": "sloping_hf", "blocks": 10000, "max_abs_block_rms_error_db": 2.65332355053771e-07, "max_gr_db": 0.0, "expected_peak": 0.010463982586749868, "last_1000_rms_dbfs": -63.279946058734104, "silence_resume_max_rms_error_db": 9.409419809193238e-08, "first_resume_signal_block": 0}
{"preset": "raw", "profile": "normal", "blocks": 10000, "max_abs_block_rms_error_db": 3.45170485510974e-08, "max_gr_db": 0.0, "expected_peak": 0.0008500000694766641, "last_1000_rms_dbfs": -82.19065164614322, "silence_resume_max_rms_error_db": 0.0, "first_resume_signal_block": 0}
{"preset": "raw", "profile": "mild", "blocks": 10000, "max_abs_block_rms_error_db": 1.626942813280422e-07, "max_gr_db": 0.0, "expected_peak": 0.004098973867446946, "last_1000_rms_dbfs": -71.18785863735559, "silence_resume_max_rms_error_db": 4.981321653727611e-08, "first_resume_signal_block": 0}
{"preset": "raw", "profile": "moderate", "blocks": 10000, "max_abs_block_rms_error_db": 1.2085410336200643e-07, "max_gr_db": 0.0, "expected_peak": 0.007564214162515856, "last_1000_rms_dbfs": -64.76733123358937, "silence_resume_max_rms_error_db": 1.110457805713066e-07, "first_resume_signal_block": 0}
{"preset": "raw", "profile": "sloping_hf", "blocks": 10000, "max_abs_block_rms_error_db": 1.4415909385590994e-07, "max_gr_db": 0.0, "expected_peak": 0.0071410542771982366, "last_1000_rms_dbfs": -65.12171645366351, "silence_resume_max_rms_error_db": 2.33529397358708e-07, "first_resume_signal_block": 0}
AI real-output regression PASS cases=20 blocks_per_case=10000 max_rms_error_db=3.03888808e-07 max_gr_db=0
```

`make -C core sanitize`, exit 0:

```text
../world/.venv/bin/python tests/sanitize.py
safety fast clean first_siren_s=0.294 first_T3_s=1.152 first_T4_s=0.780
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
