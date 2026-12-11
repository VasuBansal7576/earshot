# Portable Earshot C core — measured report

All six signal modules, their unit tests and the exact QNX adapter are implemented in `core/`. No commits were made. `make -C core test` and `make -C core sanitize` both completed successfully on the Apple M4. The development safety test detected **498/500 events (99.6%)**, with **9 false alert episodes/hour**. Two CO events were missed. This is a simulated-scene research prototype result, not a guarantee of detecting danger.

## Build, ABI and ownership

Host: `macOS-26.2-arm64-arm-64bit`. Compiler:

```text
Apple clang version 17.0.0 (clang-1700.6.3.2)
Target: arm64-apple-darwin25.2.0
Thread model: posix
InstalledDir: /Library/Developer/CommandLineTools/usr/bin
```

C build flags: `-std=c11 -O2 -Wall -Wextra -Werror -pedantic`. No framework, FFT dependency, heap allocator, threads, clock, device or other OS API is used by the core. Work buffers have fixed automatic/static sizes. The host harness alone uses Python, file I/O and a monotonic clock. `__FAST_MATH__` builds are rejected because they would invalidate NaN/Inf checks.

```sh
make -C core test                  # seven unit binaries, scene evaluation, 1M-block timing
make -C core sanitize              # ASan + UBSan, isolated out/sanitized objects
make -C core out/libearshot_core.a  # portable static core, link with libm
# QNX build system may compile the same seven .c files, or override CC and AR.
# The all target's .dylib and Python harness are for the Mac, not QNX artifacts.
```

The existing `world/.venv` supplies NumPy, SciPy and soundfile; override `PYTHON` if needed. No new runtime dependency was installed into a sibling environment. Optional clang-format 20.1.8 is isolated under `core/.tools/` and is not required to build.

`adapter.c` imports the authoritative `qnx/include/safety_engine.h` and `qnx/include/pipeline.h` directly and implements their exact types/signatures:

- `safety_init()`, `safety_process(const float[192])`: 0 none, 1 siren, 2 smoke, 3 CO, 4 horn; the returned class includes the detector hold.
- `pipeline_init(const pipeline_cfg*)`, `pipeline_configure(const pipeline_cfg*)`, and the requested `pipeline_process(raw, ai_mono_or_NULL, ai_src, safety_class, out, stats)`.
- `pipeline_cfg` contains speech/rest dB gains, ceiling dBFS and the 16-byte fit name. `normal` bypasses fitting; `mild`, `moderate`, `sloping_hf` select the hearing profiles. `sloping` is also accepted for the header comment's alias. Unknown fit names safely select normal.
- The adapter precomputes the four FIR profiles at init. Configure copies cached coefficients and preserves FIR/envelope history: no FIR design, allocation, wait or OS call in configure/process. Call init before audio starts; call configure at block boundaries on the same output thread. The singleton ABI is per process, not reentrant.
- Stateful APIs are `safety_state_init/process` and `pipeline_state_init/process`, avoiding C symbol collisions with the singleton adapter. Other modules have their own headers.

The adapter receives an already selected winner and cannot inspect its deadline metadata. QNX must select a current, warmed-up, ready result before calling it. The stateful ladder independently validates sequence, completion deadline and every AI sample. The caller must inverse-scale model output using the **source timestamp's** AGC gain FIFO, per `models/REPORT.md`; this core does not run or undo the model's input AGC. Input/AI buffers must remain stable for a call and must not alias pipeline output. No qnx/, hearing/, models/ or world/ source file was edited by this implementation.

## Safety detection

Two independent 256-point Hann-window spectra are summed in power, avoiding cancellation of opposite-phase ears. A three-bin peak/interpolated pitch in roughly 500–1875 Hz feeds a 256-block history (1.536 s); tonal occupancy, pitch range, local continuity and direction changes identify sweeps/two-tone sirens. A ~3 kHz spectral gate and coherent carrier frequency feed bounded T3/T4 timing-template windows at 0.94/1/1.06 timing scales. These templates tolerate partial masking without treating every tiny energy dip as a new beep. The canonical test patterns are the world's 0.5 s T3 beeps/gaps with a 1.5 s pause and 0.1 s T4 pulses/gaps with a 5 s pause.

Every detection reloads a 334-block hold (2.004 s). History can continue supporting a detection after the physical source stops, so source offset to final clear can exceed two seconds. Invalid samples are replaced by zero for analysis and counted in `Safety.faults`. The optional harmonic-stack horn detector is tested cleanly and is disabled in the runtime adapter/500-event evaluation. **520 Hz alarms are not implemented/tested.**

Evaluation seed is 20261211. There are exactly 100 each of wail, yelp, hi-lo, T3 and T4, each with evenly spaced active-event SNRs from -10 to +10 dB, randomized ordering, 10-second test windows and random onsets 0.35–0.85 s. `world/synth.py` generates the waveforms; all 300 sirens additionally receive its physical approaching/receding Doppler processing. Signals have random ear delays up to eight samples and interaural levels up to ±6 dB. This added-event spatialization is simple delay/level panning, not a fresh HRTF rendering. Measured active-frame stereo SNR, seeds, offsets, metadata/WAV hashes, classes and detections are retained in `out/safety_events.json`.

Backgrounds are actual `world/out/eval/*/mix_binaural.wav` mixes. `scene.json` source entries are checked to exclude sirens, alarms, danger categories and horns: **66 clean scenes, 134 excluded scenes**. Their 396 unique seconds are concatenated/repeated and the final clip cropped to exactly 3600 seconds. State carries across boundaries; no fade conceals concatenation transients. The test therefore contains an hour of playback, **not an hour of independent real recordings**. Added-event clips reuse/tile randomly offset backgrounds from that pool.

An event counts only when the intended class newly activates after its known onset. Already-active pre-onset detections do not earn credit. Latencies are block-end timestamps minus source onset, quantized to 6 ms, and the following quantiles **exclude missed events**.

| Event | Correct detections | p50 latency, s | p99 latency, s |
|---|---:|---:|---:|
| wail | 100/100 | 2.176 | 4.880 |
| yelp | 100/100 | 2.882 | 5.819 |
| hilo | 100/100 | 1.587 | 5.177 |
| T3 | 100/100 | 3.424 | 3.674 |
| T4 | 98/100 | 0.719 | 0.923 |

Overall: **498/500**, p50 **2.228 s**, p99 **5.508 s**. Any-danger detections were also 498/500. The hour produced **9 false active episodes**, occupying **19.926 s** including holds. Misses:

- Event 249: T4, -9.394 dB SNR, `scene_0182_kitchen`, seed 2032252998.
- Event 457: T4, -5.354 dB SNR, `scene_0062_kitchen`, seed 4277914727.

The final rate exceeds the aggregate 99% target on this set. CO alone is 98%, and the nonzero false rate remains a failure mode. Thresholds/template logic were developed using these same scenes/events after the initial failure; **these are development-set results, not independent held-out validation**. No real siren/alarm corpus, clinical test, subjective listening panel or arbitrary decoy rejection guarantee is claimed. The clean unit test also verifies a constant 1 kHz decoy is rejected.

### Detector compute, 1,000,000 actual blocks

`tests/bench_safety.c` measures only `safety_state_process` using a host monotonic clock around each call. It feeds precomputed runs of silence/noise/nonfinite input, a modulated siren, T3 and T4; detector state and holds carry between runs. Buffer creation, sorting and file I/O are outside the measured call. Raw durations: `out/safety_bench_ns.bin` (native little-endian uint64 nanoseconds on this M4); summary: `out/safety_timing.json`.

- Blocks: **1,000,000**; p50 **4.000 µs**; p99 **4.000 µs**.
- Worst observed: **61.000 µs**; calls exceeding 6 ms: **0**.
- Clock is host wall time and includes possible preemption; its microsecond-scale resolution is visible in quantiles. No affinity or exclusive-host control was used. This is measured timing of Earshot code, not a mathematical WCET bound, QNX timing/deadline result or OS benchmark. Loops and history windows have fixed upper bounds independent of input duration.

## Limiter and total gain

The stereo-linked limiter scans the complete available 96-frame block, computes a shared attenuation from its maximum peak, and applies no additional lookahead block. Gain can fall immediately and rise by at most the configured dB/block; a separate scalar cap bounds requested gain. A final clamp plus rounding the float ceiling toward zero guarantees the stored sample cannot round above the configured double ceiling. For NaN/Inf input or a nonfinite requested gain, the **entire block is silence**, a fault is counted, and the prior gain state remains available for the next good block.

The 10,000 independent randomized attacks cover full-scale noise, +40 dB waveforms, NaN and Inf, with randomized preceding gain. Additional checks cover FLT_MAX and in-place fault handling. Maximum stored peak was **0.501187205**, below the -6 dBFS ceiling **0.501187234** (about -6.00000050 dBFS); greatest gain-state rise was **0.100000000 dB/block**. The 10,000 attacks contain 1,445 injected fault blocks.

The pipeline additionally caps the aggregate positive gain at **12 dB** by default. Its reference is the maximum aligned-raw peak over four blocks, covering the FIR support, and its envelope is `max(0, pre-limiter_gain_relative_to_reference) + final_stage_gain_db`. The allowed envelope rises at most **0.1 dB/block**. Intrinsic attenuation does not ratchet that envelope downward. With no raw energy anywhere in this support, finite AI-only energy is suppressed to exact zero. This is a defined block-peak gain policy; it is not a pointwise bound on instantaneous acoustic SPL. The randomized raw transparency regression, gain-cap/slew test and zero-raw/huge-AI case all ran.

## NAL-R and compression

Analytic gains use the local reference's critical-loss formula and six biases for audiograms sampled at 250, 500, 1000, 2000, 4000 and 6000 Hz. Both ears of all four JSON profiles were checked. Worst analytic error: **1.78e-15 dB**. The live filter is a symmetric **221-tap 16 kHz FIR**, built from a dense interpolated amplitude response with a Hamming window and a minimum-norm symmetric correction pinning its six band responses. Worst response error at those six bands: **4.62e-14 dB**, below 0.5 dB. Exact values and reference hashes are in `out/fit_results.json`.

`hearing/nalr_fir.npz` contains **44.1 kHz** reference filters, whose own response can differ from the analytic prescription by 3.4 dB. They cannot simply be reused as 16 kHz fitting filters. All eight original NPZ arrays were read; their 44.1 kHz frequency responses match the saved reference values within 0.001 dB. Separately, the C FIR engine was loaded with those exact coefficients and compared sample-for-sample with SciPy convolution, maximum error **1.49e-08**. That checks convolution arithmetic, not equivalence of the live 16 kHz filter to PyClarity's 44.1 kHz design. Band anchors are tested; between-band response and perceptual quality are not independently validated.

Four compressor bands are formed from parallel causal one-pole lowpasses at 500/1500/4000 Hz and successive differences, which sum exactly back to the fitted signal at unity gain. Per-ear block-energy followers use 10 ms attack, 100 ms release, -30 dBFS thresholds, 2:1 ratios and 0 dB makeup by default. New compression gains interpolate over each block. Twenty steady-state tone I/O points at 250/900/2500/6000 Hz were measured; high-level attenuation exceeds low-level attenuation in every tested band. See `out/fit_results.json` and [the measured I/O plot](out/compression_curves.png).

**This compressor is an independent demonstration implementation, not a PyClarity compressor port or parity result.** The crossover topology differs; ratio/threshold values are demo choices, not a validated fitting prescription. Fit bypass is exact. FIR processing continues while bypassed to preserve recent input history. When enabled its 110-sample group delay adds **6.875 ms**. Runtime profile coefficient changes preserve state but have no dedicated FIR-profile crossfade/listening validation.

## Ladder, mixer, danger and alignment

The stateful ladder chooses BIG, then SMALL, then RAW independently for each block, accepting only ready finite results with matching sequence and `done_ns <= deadline_ns`. It never waits. Every change uses a one-block equal-power fade, from cos(0)/sin(0) to cos(π/2)/sin(π/2). If the old AI result is no longer available, its last sample is held for the fade instead of replaying an old 6 ms block or waiting on a failed process. The simpler runtime adapter has only the chosen model's current output, so this held-tail case applies to switches away from an unavailable AI.

10,000 randomized selection blocks produced 6,222 switches. In the coherent 220 Hz test (0.2-scale raw and related AI tracks), maximum adjacent-sample jump was **0.023233715**, below the explicitly chosen **0.040** threshold. Stale, late and nonfinite outputs were rejected. This metric includes natural waveform slope and does not promise a universal discontinuity bound for arbitrary discontinuous or unrelated AI signals. Equal-power fades of correlated tracks can boost intermediate power; the limiter remains after them.

Raw is delayed **64 samples = 4 ms** with a persistent interleaved stereo FIFO. Both AI results are already 64 samples behind the raw timestamp. The common delay prevents subtraction of different-time signals, and avoiding a delay change on fallback prevents time jumps. The trade-off is 64 startup zeros and 4 ms latency even in RAW-only mode. It is the same alignment offset as the model's startup shift, not a claim that complete capture/compute/I/O latency is only 4 ms.

The class mixer computes `g_speech*ai + g_rest*(raw_aligned-ai)` with the mono AI duplicated into both ears and a stereo residual. Gain targets include exact mute through +12 dB; their dB slew is limited with a -120 dB numerical mute floor and per-sample interpolation. RAW fallback is a separate unity branch and bypasses those sliders. This avoids a muted class mixer making a failed AI produce silence.

During sustained danger the pre-fit signal is `raw_aligned + 10^(-12/20)*class_mixed_AI_branch`; the detector's hold controls its duration. Entry/exit crossfade over one block. After that entry fade, the raw coefficient is exactly one even with all class sliders muted. The adapter test exercises muted sliders, danger, fitting and a runtime ceiling change.

There are material limits to the literal Law 2 wording: raw is ramped during the first 6 ms of a danger transition; an added opposite-phase AI track can cancel some waveform; fitting/compression can alter it; and **a hard output ceiling cannot also guarantee output >= input for input above that ceiling**. Law 3 wins that conflict. No claim of a universal post-limiter danger-level >= input proof is made. QNX process isolation, priority, restart, IPC/readiness, warmup and real-time scheduling are outside this plain-C core and were not tested here.

## RAW-only scene WAV

`world/out/talk_with_friend/mix_binaural.wav` ran through the actual ladder → mixer → danger stage (inactive) → fit (normal bypass) → limiter chain. Output: [out/talk_with_friend_raw_pipeline.wav](out/talk_with_friend_raw_pipeline.wav), **480064 frames**, stereo float WAV, 16 kHz, source duration plus the 64-sample drain. Peak **0.501187205**, faults **0**. Maximum difference from a simply delayed source is **0.306491017**, because this scene exceeds the -6 dBFS ceiling and limiting/recovery are active. A separate 1,000-block randomized RAW stream entirely below ceiling matched the 64-sample FIFO exactly (maximum error zero).

Source SHA-256: `8fdc52cb7f322b997b1b9aa2a62e2457fd2968ad8b09fecdb4fcf52c6c1c2b14`. Output SHA-256: `fb9c3cdddf00ab94b37e511222955b967d18842420cc671063e162147137374e`. Source audio attribution remains in its sibling scene metadata; see `NOTICE.md`.

## Failures retained

The initial edge-counter alarm implementation detected only 329/500 (65.8%) because brief masking dropouts and spurious short tones destroyed beep counts. Its actual log and event evidence remain in `out/initial_evaluation.log` and `out/initial_safety_events.json`. Timing-template recognition replaced that implementation. The first pipeline gain policy also treated ordinary attenuation from a recent-window peak reference as a gain reduction, repeatedly ratcheting RAW toward silence. That bug was corrected and the 1,000-block exact-transparency regression added. The final two T4 misses and nine false episodes/hour above remain unresolved limits; no hidden pass is assigned to them.

`out/manifest.json` records the current source and authoritative ABI hashes. No QNX compile/run, Bluetooth playback, measured acoustic SPL or medical/safety validation was performed by this core implementation.

## Actual final test output

Command: `make -C core test` (exit 0). Copied verbatim:

```text
safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass
limiter PASS attacks=10000 peak=0.501187205 ceiling=0.501187234 max_gain_rise_db=0.100000000 faults=1445
fit PASS analytic_and_FIR_max_error_db=0.000000000 bypass=exact FIR_impulse=pass
ladder PASS random_blocks=10000 switches=6222 max_adjacent_jump=0.023233715 threshold=0.040 stale_late_nonfinite=pass
mixer PASS stereo_residual=preserved max_gain_rise_db=1.000000000 mute=exact
pipeline raw-only transparency PASS blocks=1000 max_error=0.000000000
pipeline PASS blocks=1000 danger_with_muted_sliders=exercised peak=0.050888624 total_gain_cap_and_slew=pass fault_silence=pass
adapter PASS exact_QNX_ABI config_mute_danger_fit_ceiling=pass
../world/.venv/bin/python tests/evaluate.py
evaluation backgrounds alarm_free=66 excluded_danger=134
safety background duration_s=3600 false_events=9 false_alarms_per_hour=9.000 active_s=19.926
safety events processed=100/500
safety events processed=200/500
safety events processed=300/500
safety events processed=400/500
safety events processed=500/500
safety summary {"alarm_free_scene_count": 66, "any_danger_detected": 498, "background_unique_duration_s": 396.0, "classes": {"T3": {"detected": 100, "events": 100, "p50_latency_s": 3.424496251353192, "p99_latency_s": 3.6738069704485885, "rate": 1.0}, "T4": {"detected": 98, "events": 100, "p50_latency_s": 0.7193914198270925, "p99_latency_s": 0.9231195590913774, "rate": 0.98}, "hilo": {"detected": 100, "events": 100, "p50_latency_s": 1.5868270715118067, "p99_latency_s": 5.177391192389314, "rate": 1.0}, "wail": {"detected": 100, "events": 100, "p50_latency_s": 2.1758579006722454, "p99_latency_s": 4.879561046936425, "rate": 1.0}, "yelp": {"detected": 100, "events": 100, "p50_latency_s": 2.88166047253908, "p99_latency_s": 5.818768878666543, "rate": 1.0}}, "detected_correct_class": 498, "detection_rate": 0.996, "events": 500, "excluded_danger_scene_count": 134, "false_active_s": 19.926000000000002, "false_alarms_per_hour": 9, "p50_latency_s_detected_only": 2.228384134141181, "p99_latency_s_detected_only": 5.508288331725183}
fit reference PASS profiles_ears=8 max_formula_db=0.000000000 max_live_FIR_db=0.000000000 original_NPZ_convolution_max_error=1.49e-08
compressor PASS steady_state_curves=20 high_level_attenuation_increases=4/4
pipeline RAW WAV frames=480064 peak=0.501187205 faults=0 delayed_raw_max_error=0.306491017 file=out/talk_with_friend_raw_pipeline.wav
evaluation complete elapsed_s=12.000 safety_acceptance_99pct=PASS
./out/bench_safety
safety timing M4 blocks=1000000 p50_us=4.000 p99_us=4.000 worst_observed_us=61.000 over_6ms=0 elapsed_s=3.644 hits=553392
```

Command: `make -C core sanitize` (exit 0). Copied verbatim:

```text
../world/.venv/bin/python tests/sanitize.py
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
