# Integrated AI/mixer gain-ratchet fix

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../docs/evidence/field/RESULTS.md) and [current commands](../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

**Fixed and reproduced on the Mac with real restored BIG/last PyTorch output.** All five presets × all four fitting profiles passed **10,000 AI-mode blocks each** through the exact public QNX adapter ABI. Maximum block-RMS error against the intended mix/fitting reference: **3.04e-07 dB**, below the requested 3 dB tolerance; gain reduction was **zero throughout every below-ceiling case**. All 20 configurations resumed on the first expected speech block after silence. No commits; changes confined to `core/`; no adapter ABI changes.

## Reproduction and cause

Read the integration evidence `bridge/out/real-smoke/{in,out}.wav`, its summary and `qnx/logs/real-smoke.log`: BIG, café +6/−20, normal fit, output roughly -147 dBFS with ~118 dB reported reduction in the supplied summary. The host reproduction uses the checked `models/ref_vectors/big-last/input.f32` and timestamp-inverse-AGC-restored `output.f32` (manifest: `models/ref_vectors/big-last/manifest.json`). Stereo planar input is converted to interleaved samples; AI already has its 64-sample delay, and raw is aligned by the live pipeline. Data is repeated for 10,000 blocks with exactly +6/−20 controls. It is reference-output replay, not a new neural inference run or a QNX rerun.

To separate the bug from genuine limiting, both input and AI were scaled by 0.001. Expected peak was only **0.001274587**, far below 0.501187234. Yet the old pipeline's block 500 output was **-157.209 dBFS**, against **-80.717 dBFS** intended, with **76.492 dB** phantom gain reduction. By block 10,000 reported reduction was **1107.878 dB**. Evidence: [validation/ai_ratchet_before.json](validation/ai_ratchet_before.json).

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

The standalone limiter test additionally injects a +40 dB block followed directly by 500 quiet blocks: the **first quiet block is transparent**, with zero reduction; no waiting for a slow release is allowed. It separately checks overload → silence → speech. All 10,000 random ceiling/NaN/Inf attacks and requested-gain slew checks still pass. [validation/ai_gain_regression.json](validation/ai_gain_regression.json) retains complete results and source hashes.

## Native-level real AI audio

A second 10,000-block render uses the real references at their native level with +6/−20 and normal fit. The independent current-peak-limited reference matches the actual output within **5.95e-08 absolute sample error** and **5.85e-07 dB reduction error**. There are **1010 genuinely over-ceiling blocks**, so real limiting is exercised rather than disabled.

- Block 500 output: **-20.717 dBFS**, reduction **0.0 dB**.
- First / last 1,000-block RMS: **-21.653 / -21.342 dBFS**; no decay toward silence.
- Stored peak: **0.501187205**, within the -6 dBFS ceiling.
- Output: `out/big_real_ai_cafe_fixed.wav`, 60 s float stereo 16 kHz. Native replay statistics: [validation/ai_native_render.json](validation/ai_native_render.json). It repeats the 12 s real model reference five times; it is not new perceptual validation.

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
