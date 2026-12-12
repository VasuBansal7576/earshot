# Shipping QNX hearing-outcome captures

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../docs/evidence/field/RESULTS.md) and [current commands](../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

Output root: `bridge/out/haspi`. All 78 runs used `--no-play`; no HASPI scoring, held-out detector evaluation, or commits were performed.

Six original 30-second demos were each captured at mild, moderate and sloping_hf. The first 30 entries of world/out/eval/index.json were each captured for their original six seconds at moderate, once with both real ORT workers and once with both workers/supervisors stopped. The same real shipping pipeline, fitting, safety and limiter remained active. Full batch audio duration: 900 seconds.

Natural presets: street → street (+3/−24 dB); home_alone → home (+4/−6 dB); cafe, kitchen, park and talk_with_friend → cafe (+6/−20 dB). All eval conditions use cafe. The existing control name sloping selects the requested sloping_hf fit. RAW is a verified ladder path, not the similarly named raw gain preset.

Each output directory contains out.wav, exact sent in.wav, meta.json, source-sequence trace.jsonl, bridge.log, timing.csv and summary.json. The index.json enumerates the 78 scene metadata files; build-manifest.json pins the deployed shipping build inputs. Meta records source/output hashes, fit, preset, histogram over returned source blocks, safety episodes, near-silent counts and alignment provenance. Repeated host-starvation processing ticks are recorded separately from the returned-block histogram.

Separate stereo impulse captures measured **174 samples in both ears for every fit**: 64 alignment +110 group delay from the shipping 221-tap FIR. AI captures use this same fixed delay through the verified64-sample model contract; it was not freshly measured by correlating each AI-altered scene. Host transport RTT is separate in timing.csv. No WAVs were normalized, trimmed, padded or resampled. Every sent scene matches its original source samples exactly, and each returned WAV has the same frame count. Calibration artifacts live under _calibration/.

Correction to older runtime prose: the deployed shipping FIR is221 taps, not129. Older acceptance metadata called its startup boundary128 frames, but its Python diagnostic actually skipped two96-frame blocks (192 frames). The current capture metadata reports192 accurately. Near-silent means input96-frame RMS >−60dBFS with output <−100dBFS; total and counts after the first192 frames are both retained.

New sequences reset AI/AGC and safety; output flushes three zero blocks into scratch to clear FIR/delay. Compressor envelopes and mixer slew state persist between captures. RAW bypasses the speech/rest mixer while retaining the same fitting/compressor/limiter. Safety episodes are observations, not false-positive labels: demo/eval sources include genuine danger signals.

| Condition | Captures | Audio seconds | Near-silent total / after startup | Exact-zero blocks | RAW / SMALL / BIG blocks | Safety episodes |
|---|---:|---:|---:|---:|---|---:|
| ai_mild | 6 | 180 | 4 / 0 | 0 | 25 / 25 / 29950 | 4 |
| ai_moderate | 36 | 360 | 26 / 0 | 0 | 88 / 139 / 59773 | 24 |
| ai_sloping_hf | 6 | 180 | 4 / 0 | 0 | 8 / 43 / 29949 | 4 |
| raw_moderate | 30 | 180 | 17 / 0 | 0 | 30000 / 0 / 0 | 20 |

All timing/fault statements concern this Earshot application in its emulated test setup. These simulated-scene captures do not establish medical, acoustic or subjective hearing benefit.


## Alignment retries and scoring handoff

Canonical captures: 78; eligible: 78; excluded: 0. Every eligible capture has **zero midstream host-repeat ticks**. A single untransmitted final-sequence repeat is tracked separately and does not alter returned samples. At most two retries were allowed per condition. Prior attempts remain under `_superseded/` with `exclude_from_haspi=true`. All auxiliary calibration/probe captures are also excluded. **Use score_index.json**, which enumerates eligible canonical metadata only. No HASPI was computed.

Every canonical meta contains `host_contention_suspected`, `capture_retry_count`, `exclude_from_haspi`, and an exclusion reason where applicable. The contention flag is a diagnostic suspicion: initial >5% fallback or midstream starvation, or median sampled non-QEMU host CPU ≥40% during re-capture. macOS percentages sum across processes, with100% representing one core. This heuristic does not establish causality or CPU saturation.

## Diagnostic-only instrumentation

The shipping runtime now records monotonic timestamps around ai_step, each candidate's availability/deadline status, and a low-priority worker-result trace including late completions. Scheduling priorities/masks, core archive, models, fitting and ladder decisions were unchanged. The internal shared-memory version is0x45530302; TCP wire format is unchanged. Original and instrumented build manifests are separate; each canonical meta points to its actual build. All10 currently deployed binary hashes match the instrumented manifest.

Matched café output slack p99: **5.970208 → 5.970084ms**. Output work p99: **118.793 → 110.502µs**; median **34.917 → 37.709µs**. The added work is negligible relative to6ms at this observed resolution; sequential runs with varying host state do not isolate causal overhead. These are Earshot application measurements, not an OS benchmark.

## Café timing and step-down reasons

**Canonical scoring run:** ladder {'RAW': 39, 'SMALL': 66, 'BIG': 4895}; midstream repeats 0; host samples {'median': 104.19999999999997, 'max': 150.49999999999994, 'definition': 'Sum of macOS ps recent per-process CPU percentages excluding QEMU; 100% is one host core. Not a scheduling-interference measurement.'}; contention suspected=True.

- BIG ai_step wall p99=5.976563ms, max=12.728500ms; source→step-start p99=1.196142ms; source→ready p99=7.013854ms.
- SMALL ai_step wall p99=3.164531ms, max=8.964208ms; source→step-start p99=3.053671ms; source→ready p99=5.553590ms.

Step-down reasons: {"BIG absent at decision; later completed after deadline": 86, "BIG present but completed after deadline": 9, "BIG absent at decision; eventual timestamp timely but unavailable at read": 7, "BIG absent at decision; no completed result observed (skip/failure)": 3}. Per-event classification is in `step_down_events.jsonl`; raw candidate statuses remain in `trace.jsonl`, with eventual timings in `workers.jsonl`.

**Separate café probe after bounded low-load wait (quiet not guaranteed):** ladder {'RAW': 0, 'SMALL': 4, 'BIG': 4996}; midstream repeats 0; host samples {'median': 60.95, 'max': 107.39999999999999}; contention suspected=True.

- BIG ai_step wall p99=2.050715ms, max=11.033458ms; source→step-start p99=0.153834ms; source→ready p99=2.181751ms.
- SMALL ai_step wall p99=1.020255ms, max=2.640917ms; source→step-start p99=0.160669ms; source→ready p99=1.147405ms.

Step-down reasons: {"BIG absent at decision; later completed after deadline": 3, "BIG absent at decision; eventual timestamp timely but unavailable at read": 1}. Per-event classification is in `step_down_events.jsonl`; raw candidate statuses remain in `trace.jsonl`, with eventual timings in `workers.jsonl`.

The observed application-boundary causes are missing publication at output decision and completion after the fixed source deadline. Safety episodes override audible mixer content but **do not select the ladder source**. ai_step wall duration includes preemption and ORT waits; source→ready also includes wake-up, state reset, AGC and publication. These traces do not isolate host vCPU scheduling from guest scheduling or model compute. A quiet snapshot before capture did not guarantee continuously quiet host activity; retain the host CPU fields rather than claim the scorer was the sole cause. No performance fix was attempted.

Plot: `qnx/screens/haspi-timing-diagnostics.png`.

![Earshot application timing](screens/haspi-timing-diagnostics.png)
