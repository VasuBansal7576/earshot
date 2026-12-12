# Aurchestra on Apple M4 — measured feasibility

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../docs/evidence/field/RESULTS.md) and [current commands](../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

## Decision

**GO for a Mac prototype using the large single-output checkpoint; NO-GO for declaring the complete Earshot AI validated.** All four downloaded checkpoints run, export and pass audio parity. Every host p99 fits the 3 ms target, but 5-output/2-thread and both 20-output runs exceed the 6 ms budget at least once. The 20-output speech track fails this scene, and small does not improve its speech SNR. Large single-output at fixed 0.01 input gain gives 3.71 dB improvement over the full 12-second test. This does not establish QNX timing, quality across scenes, binaural output preservation, safe hearing-aid behavior, or suitability of the datasets for unrestricted reuse.

## Host and exact scope

Apple M4 MacBook Air, 16 GiB RAM; macOS 26.2 build 25C56; arm64; uv-managed CPython 3.11.14 at `models/.venv`; PyTorch 2.15.0, ONNX 1.23.2, ONNX Runtime 1.32.0 CPUExecutionProvider. Installed package pins: `requirements.lock.txt`. All work stayed in `models/`; README and plan sections A/latency were read, no outside source edits and no commit.

The [paper](https://arxiv.org/abs/2603.00395v3), [code](https://github.com/ooshyun/fine_grained_soundscape_control), and [public weights](https://huggingface.co/ooshyun/fine_grained_soundscape_control) are real. Exact revisions/URLs/byte counts/hashes/licence evidence: `PROVENANCE.md`, `downloads/urls.json`, `SHA256SUMS.tsv`. HF declares MIT; no licence file text exists in the code/model repositories at these revisions, and GitHub reports no licence. The code MIT declaration is verified in the README and paper Appendix D; the earlier inference from a missing standalone file was too strong.

## What was actually downloaded

| Local name | HF alias | Actual trainable parameters | Layers | Inputs → outputs |
|---|---|---:|---:|---|
| small | raspberry_pi | 416,690 | 6 | 2 ears → 1 mono selected class |
| big | orange_pi | 498,146 | 6 | 2 ears → 1 mono selected class |
| big5 | orange_pi_5out | 500,458 | 6 | 2 ears → 5 mono selected classes |
| big20 | orange_pi_20out | 509,128 | 6 | 2 ears → 20 mono class channels |

These measured counts differ from the card's claimed 0.5M/3-layer small and 1.9M large; checkpoint/config identities take precedence. All learned tensor names/shapes load with `strict=True`, no missing/unexpected keys. Main export/parity/bench uses `best.pt`, not a claim of having reproduced the paper's final reported models/quality. Small and big `last.pt` are also downloaded and tested in the separate quality controls.

## Streaming contract

16,000 Hz, 96 new samples/block (6 ms), 64-sample lookahead (4 ms), 96-sample lookback; rectangular 256-point STFT with 129 complex bins. One exported step takes `audio [1,2,96]`, dynamic `embedding [1,20]`, and explicit float32 state. It emits `output [1,nO,96]` and every updated state tensor. Each `out/*-interface.json` lists names, shapes and order. Batch size is fixed at 1.

State includes rolling audio `[1,2,160]`, causal input conv `[1,4,2,129]`, deconv `[1,D,2,129]`, six LSTM hidden/cell pairs `[1,129,64]`, and synthesis `[nO,160,2]`. Frequency recurrence is bidirectional within the current frame; temporal recurrence is causal. Zero initialization carries a 64-sample startup shift relative to source timestamps. Keep that delay in a live pipeline; listening WAVs trim it and include one zero flush block. Algorithmic buffering is approximately 10 ms before compute/I/O, not 6 ms end-to-end.

Class indices (alphabetical, matching dataset and SED source):

`alarm_clock, baby_cry, birds_chirping, car_horn, cat, cock_a_doodle_doo, computer_typing, cricket, dog, door_knock, glass_breaking, gunshot, hammer, music, ocean, singing, siren, speech, thunderstorm, toilet_flush`.

Speech is index 17. Single-output checkpoints use one-hot conditioning and need another model execution/state per additional class. Five-output channels follow the sorted selected-class order; our five selected labels are alarm_clock, birds_chirping, dog, siren, speech, so speech channel is 4. Twenty-output channels use global class indices. These are learned supported classes, not proof that the model detects or separates all of them accurately. Outputs target the **mean of both ears**, as upstream training code confirms; dual-mono playback is not preservation of spatial hearing.

## Export and numerical checks

Direct legacy PyTorch ONNX export failed for all variants: `RuntimeError: Unknown number type: complex`. `export_onnx.py` replaces FFT/IFFT with equivalent fixed float32 DFT matrices and replaces overlap-add with a fixed one-block expression; neural weights are untouched. Opset 18, standard ONNX ops, no external weights file or custom kernel. ONNX checker succeeds for every model.

An upstream bug retains up to 160 synthesis frames because it slices the frame axis using a sample-window length. The adapter retains 2 sufficient frames. The initial state-size failure is recorded, and final streaming output is additionally checked against the **unmodified one-shot upstream network**, not merely against the export wrapper.

500 consecutive real-audio blocks (3 seconds) per model, independent carried states for original FFT PyTorch, real-matrix PyTorch and ONNX. Zero states only at start. All output comparisons pass max error ≤1e-4 and output SNR ≥60 dB:

| Model | Max audio error | Output SNR dB | Stream vs original one-shot max error |
|---|---:|---:|---:|
| small | 3.13e-07 | 123.17 | 1.04e-07 |
| big | 1.79e-07 | 126.77 | 9.69e-08 |
| big5 | 3.39e-07 | 118.88 | 1.38e-07 |
| big20 | 5.31e-08 | 118.19 | 5.75e-08 |


`out/parity.json` has complete results, including matrix-vs-FFT and all-state errors. The maximum internal-state error for small is ~2.10e-4; audio error remains ~3.13e-7. The acceptance threshold above applies to audio, not to every recurrent cell. Parity WAVs: `out/{model}_parity_pytorch.wav`, `out/{model}_parity_onnx.wav`.

## CPU compute timing — actual 10,000-block runs

Each row is one sequential 10,000-block run after 300 warmup blocks. One ORT session at a time. 1/2 intra-op threads, 1 inter-op thread, sequential executor, CPU provider. `perf_counter_ns` surrounds `session.run` plus feeding every returned state into the next call; includes DFT/IDFT, tensor outputs and Python state round trip. Input blocks repeat the 12-second real waveform. Model/session creation, warmup, WAV I/O, scheduling/audio-device delay, QNX IPC and safety/mixing processing are excluded.

| Model | Threads | p50 ms | p99 ms | Max ms | >3 ms / >6 ms |
|---|---:|---:|---:|---:|---:|
| small | 1 | 0.843 | 0.867 | 0.912 | 0 / 0 |
| small | 2 | 0.658 | 0.690 | 1.020 | 0 / 0 |
| big | 1 | 2.467 | 2.533 | 5.670 | 9 / 0 |
| big | 2 | 1.443 | 1.549 | 3.807 | 2 / 0 |
| big5 | 1 | 2.127 | 2.516 | 3.960 | 7 / 0 |
| big5 | 2 | 1.457 | 1.800 | 7.005 | 6 / 1 |
| big20 | 1 | 1.543 | 2.469 | 9.295 | 8 / 1 |
| big20 | 2 | 1.530 | 2.195 | 12.977 | 9 / 1 |


Raw nanoseconds: `out/bench-{model}-{threads}t-ns.npy`. Machine-readable metadata: `out/bench.json`; stdout `logs/bench.log`. Workload/clock/thermal state, OS scheduling and other agents' host activity were not controlled. No affinity, QNX VM, real-time deadline or concurrent big+small ladder test was run. These are host feasibility measurements, not a 6 ms worst-case guarantee or QNX timing. The 10 ms buffering remains in addition to compute.

## Real WAVs and quality limitations

Input: actual CC BY 4.0 LibriSpeech speech, deterministic generated pink-ish noise and synthetic siren. Two ears have independent delay/level cues; no HRTF or recorded binaural microphones. Exactly 12 seconds, stereo, 16 kHz, float32 WAV; hashes and exact corpus members recorded. Training targets use mean-of-ears references, so the final diagnostic uses the same target convention. No hearing-loss simulation, HASPI or listening-panel test ran.

Listen to:

- `out/input_mix.wav`
- `out/big_gain0.01_speech_kept_onnx.wav` — recommended positive-result listening clip, matched PyTorch file beside it
- `out/small_speech_kept.wav`
- `out/big_speech_kept.wav`
- `out/big5_speech_kept.wav`
- `out/big20_speech_kept.wav`
- `out/{model}_separated_pytorch.wav` for all emitted class channels; `*_dual_mono.wav` for stereo playback convenience.
- `out/reference_speech_binaural.wav`, `reference_noise_binaural.wav`, `reference_siren_binaural.wav` for known stems.

The unscaled clip's speech scores (no fitted gain, no score-maximizing time shift):

| Model (best.pt) | Input SNR dB | Speech output SNR dB | SNR improvement dB |
|---|---:|---:|---:|
| small | 3.55 | 1.34 | -2.22 |
| big | 3.55 | 3.88 | +0.33 |
| big5 | 3.55 | 1.75 | -1.80 |
| big20 | 3.55 | 0.00 | -3.55 |


This custom scene is not an in-distribution reproduction of the paper dataset: near-full-scale input, simple ITD/ILD spatialization, synthetic siren/noise. The following **3-second diagnostic** tests a fixed 0.01 input gain (inverse output gain) and upstream-preferred `last.pt`; it also requests speech alone for multi-output checkpoints. Scores must be compared within that 3-second diagnostic, not against the 12-second table:

| Model | Weights | Input gain (inverse applied to output) | Output SNR dB | Improvement dB |
|---|---|---:|---:|---:|
| small | best | 1 | 0.93 | -2.53 |
| small | best | 0.01 | 2.81 | -0.65 |
| small | last | 1 | 0.83 | -2.63 |
| small | last | 0.01 | 2.55 | -0.91 |
| big | best | 1 | 4.03 | +0.56 |
| big | best | 0.01 | 7.36 | +3.90 |
| big | last | 1 | 4.03 | +0.56 |
| big | last | 0.01 | 7.32 | +3.86 |
| big5 | best | 1 | 3.08 | -0.38 |
| big5 | best | 0.01 | 1.84 | -1.62 |
| big20 | best | 1 | -0.00 | -3.46 |
| big20 | best | 0.01 | 0.00 | -3.46 |


`out/quality-controls.json` records every row and output filename. The 20-output speech track can be extremely weak on this scene; it is unsuitable for claiming reliable all-class metering on this evidence. Do not present successful numerical parity as useful sound separation. No subjective listening result is claimed.

Full **12-second** confirmation of the promising large-model input-level control: fixed 0.01 input gain, 100× output gain, same best.pt and same original mixture. Input SNR 3.55 dB → output SNR 7.26 dB, improvement **+3.71 dB**. Full-stream original PyTorch/ONNX parity max error 7.56e-06, SNR 106.18 dB, output peak 0.653, all finite. Exact results: `out/scaled-audio.json`. Listen to `out/big_gain0.01_speech_kept_onnx.wav` and `out/big_gain0.01_speech_kept_pytorch.wav`. This confirms a usable result on one scene; it does not determine a robust automatic level policy or reproduce the paper's reported 12 dB gains.

## Failures, workarounds and reproduction

Every observed failure/workaround is described in `failures.md`, including the failed speech URL, missing standalone licence file, direct export errors, synthesis-state issue and corrected exploratory quality reference. Full tracebacks and logs are retained. The main tests actually ran; commands below recreate the final artifacts:

```sh
cd models
# Existing source was cloned here and not modified:
git clone --depth 1 https://github.com/ooshyun/fine_grained_soundscape_control.git upstream
git -C upstream fetch --depth 1 origin 135eaeb99834f92ff3afb6e58843f0f564ef2105
git -C upstream checkout --detach 135eaeb99834f92ff3afb6e58843f0f564ef2105
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv venv --python 3.11 .venv
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv pip install --python .venv/bin/python -r requirements.lock.txt
.venv/bin/python fetch.py
.venv/bin/python make_audio.py --prepare-only
.venv/bin/python export_onnx.py --try-direct > logs/export.log 2>&1
.venv/bin/python parity.py > logs/parity.log 2>&1
.venv/bin/python make_audio.py --render-only > logs/audio-render.log 2>&1
# Run benchmarks alone, not concurrently with inference/rendering checks.
.venv/bin/python bench.py > logs/bench.log 2>&1
.venv/bin/python quality_controls.py > logs/quality-controls.log 2>&1
.venv/bin/python render_scaled.py > logs/scaled-render.log 2>&1
.venv/bin/python write_reports.py
```

For an existing populated directory, skip `git clone` and environment creation. Initial install used the minimal inference/export packages listed in `logs/install.log`, rather than the upstream training/SED dependency stack. `torchaudio` is installed but unused by these scripts.

Next decision gates: confirm intended checkpoint identities and applicable dataset reuse terms; select an input-level policy based on representative scenes; verify class quality and stability with actual HRTFs; port **the exact hashed ONNX files** to QNX ORT and rerun parity/timing there. Public claims about safe hearing-aid behavior, guaranteed worst-case deadlines or preserved binaural localization remain no-go on this probe.

## In-distribution quality

Measured 2026-12-11; supersedes the original hand-made-scene quality estimate. **Best observed causal setting on this test subset: big/last.pt with agc, mean speech SI-SNRi 7.98 dB and SNRi 12.09 dB over 24 mixtures.** Best mean speech SI-SNRi across all measured policies is 9.23 dB (big/last, rms); the offline RMS reference, if selected, is explicitly non-causal. The best observed model/checkpoint/policy row is selected after comparing this test subset and is therefore not an independent estimate of an optimised system. These are class-conditional subset results, not a reproduction of the complete paper benchmark.

### Data and exact match to the training recipe

Read `TRAINING_DISTRIBUTION.md` for the full source trace. The authors actually supply a **216,707,376-byte mini dataset**, and their README/paper explicitly declare code MIT. The initial report missed those declarations. Exact licence quotes and source identities are now in `PROVENANCE.md`.

Used their original `MisophoniaDataset` and `CIPICSimulator`, not hand-made delays/noise or the newer simplified YAML trainer. Kept the supplied test audio files and **9 held-out HRTF subjects**, native HRIR resampling/convolution, per-source LUFS normalization, original sorted target mapping, 16 kHz/5-second windows, 1–3 non-target interferers and 1 continuous TAU noise source. The only sampling change is a declared quota: **speech and siren occur in every mixture**, with 2, 3, 4 or 5 foreground classes (six examples each), additional classes drawn randomly. Fixed seeds 10000–10023 and explicit global NumPy seeding make the otherwise partly non-deterministic level draws reproducible. `out/quality/set/manifest.json` and each scene's metadata record original sources, HRTF subject/directions, exact loudness draws and levels. Mixture RMS ranges -50.80 to -37.99 dBFS, median -44.49 dBFS.

This is a **training-recipe-matched, class-stratified mini subset**, not the complete distribution. The mini has only one event file per class/split, at most 20 background categories and 10 noise recordings per split. Its test speech source is the short FSD50K child utterance `102965.wav`, repeatedly cropped/padded at different positions; 24 mixtures are not 24 independent speakers. There are no room BRIRs or added reverb in these checkpoint configs, only CIPIC HRTFs. The paper's prose says 1–2 interferers and 3–5-second event durations; packaged code uses 1–3 and crops/pads whole windows. Those differences are not concealed.

Eight **separate validation-split** scenes (seeds 9000–9007, different source files and validation HRTF subjects) were used for level calibration and four-candidate AGC selection. No test scores were used to select its target. Four validation candidates were 0.0015, 0.003, 0.0051717 and 0.008 RMS; 0.003 won for mean speech SI-SNRi on big/best.pt. Exact candidate/per-mixture scores: `out/quality/agc-tuning.json`.

### Measurements and paper comparison

All rows use both requested checkpoints with strict loading: big best/last and big5 best/last. Inference is original PyTorch; metrics are the **unmodified upstream `src/metrics/tse.py`** (`Metrics` and `compute_metrics_tse`). Report both SI-SNRi (zero mean) and SNRi; `results-all.json` also preserves SI-SDRi because upstream eval uses that function despite naming the paper figure SI-SNRi. Baseline is mean-of-ears mixture; target is the mean of the HRTF-filtered target ears. No fitted output gain, best time shift, permutation oracle or removed warmup interval. Means ± population SD across **24 entire five-second mixtures**; each mixture has weight one.

Policies:

- `native`: original per-source −50 LUFS noise, −45…−35 LUFS foreground, −50…−40 LUFS interferers, then HRTF/sum and only conditional peak attenuation.
- `hot`: same waveform multiplied by **20 (+26.02 dB)**, without AGC, to expose level sensitivity; float inference has no simulated ADC clipping. Predictions are returned to the common source amplitude for scoring.
- `rms`: whole-clip, offline RMS matching to the validation median **0.0051717**. This uses future samples and is a diagnostic reference, not the proposed streaming policy.
- `agc`: causal AGC target equal to that validation median.
- `agc_tuned`: same causal AGC with **0.003 RMS** target, selected using validation quality only. No extra lookahead.

| Model | Weights | Input policy | Speech SI-SNRi dB | Speech SNRi dB | Siren SI-SNRi dB | Siren SNRi dB |
|---|---|---|---:|---:|---:|---:|
| big | best | native | 6.43 ± 8.31 | 11.98 | 4.65 ± 3.82 | 6.77 |
| big | best | hot | -1.27 ± 1.48 | 2.20 | -8.46 ± 5.77 | 2.37 |
| big | best | rms | 9.05 ± 5.72 | 12.75 | 4.58 ± 3.79 | 6.72 |
| big | best | agc | 7.78 ± 6.55 | 12.12 | 4.63 ± 4.09 | 6.80 |
| big | best | agc_tuned | 7.24 ± 11.10 | 12.96 | 4.72 ± 3.80 | 6.81 |
| big | last | native | 6.65 ± 7.78 | 11.98 | 4.64 ± 3.80 | 6.76 |
| big | last | hot | -1.24 ± 1.48 | 2.22 | -9.13 ± 6.15 | 2.37 |
| big | last | rms | 9.23 ± 5.18 | 12.75 | 4.57 ± 3.75 | 6.70 |
| big | last | agc | 7.98 ± 5.80 | 12.09 | 4.63 ± 4.04 | 6.79 |
| big | last | agc_tuned | 7.33 ± 11.06 | 13.00 | 4.71 ± 3.78 | 6.79 |
| big5 | best | native | 5.61 ± 5.61 | 11.53 | 5.50 ± 3.11 | 7.53 |
| big5 | best | hot | -7.51 ± 8.47 | 8.69 | -2.05 ± 4.06 | 4.28 |
| big5 | best | rms | 5.44 ± 5.65 | 11.49 | 5.53 ± 3.34 | 7.61 |
| big5 | best | agc | 5.59 ± 5.93 | 11.52 | 5.45 ± 3.53 | 7.53 |
| big5 | best | agc_tuned | 2.93 ± 6.41 | 10.84 | 5.33 ± 3.45 | 7.49 |
| big5 | last | native | 5.53 ± 5.66 | 11.51 | 5.52 ± 3.11 | 7.54 |
| big5 | last | hot | -7.57 ± 8.56 | 8.72 | -1.97 ± 4.03 | 4.31 |
| big5 | last | rms | 5.32 ± 5.69 | 11.46 | 5.54 ± 3.34 | 7.61 |
| big5 | last | agc | 5.47 ± 5.96 | 11.48 | 5.46 ± 3.52 | 7.54 |
| big5 | last | agc_tuned | 2.80 ± 6.39 | 10.80 | 5.35 ± 3.44 | 7.50 |

Five-output aggregate over **all active foreground classes**, averaged within each mixture using upstream matching:

| Weights | Policy | All active SI-SNRi dB | SNRi dB |
|---|---|---:|---:|
| best | native | 7.50 | 10.68 |
| best | hot | -3.06 | 6.47 |
| best | rms | 7.56 | 10.71 |
| best | agc | 7.59 | 10.69 |
| last | native | 7.49 | 10.68 |
| last | hot | -3.03 | 6.49 |
| last | rms | 7.53 | 10.70 |
| last | agc | 7.56 | 10.68 |
| best | agc_tuned | 6.62 | 10.41 |
| last | agc_tuned | 6.60 | 10.40 |

All means, SDs, minima/maxima and negative-improvement counts are in `out/quality/summary-all.json`; 1,200 class/aggregate rows are in `results-all.json`, alongside original/tuned CSV files. For the best causal speech row, **3/24** have negative SI-SNR improvement, minimum **-8.97 dB**. The mean must not be used to hide those failures. Validation quality tuning selected 0.003 RMS, but it did not outperform the simple validation-median target on the test set. This failure to generalize is retained in the tables; the final demos use their stated median-level policy rather than presenting the validation score as test performance. `check-*.wav` retains scene 0 outputs for policy/checkpoint inspection. The worst large/last median-AGC speech case is additionally rendered in `out/quality/failure-example/` as `mixture.wav`, `reference_speech.wav` and `extracted_speech.wav`, with common playback gain and original metadata; its SI-SNR improvement is negative despite positive SNR improvement.

Paper v3 Table 2 reports single-output SI-SNRi of **11.93, 11.10, 9.79 and 9.33 dB** for 2–5 foreground sources, and five-output values of **10.29, 10.27, 9.87 and 9.84 dB**. Those are averages over broad classes/2,000 test mixtures. Table 3 FiLM-all reports **12.26 dB SNRi / 10.16 dB SI-SNRi**. Our existing checkpoints use FiLM-all-except-first, and our speech+siren-biased mini pool has much smaller content diversity. Therefore this experiment does **not** establish ±1 dB reproduction of the paper, even when individual SNRi figures are similar. Merely attaining ~12 dB SNRi can mask suppression/distortion of a weak target, as the SI-SNRi/outlier results show.

### Simple streaming input-level policy

Implementation: **`agc.py` and allocation-free `agc.h`**. Process 96 samples/ear, same scalar gain for both ears. Initialize power to 0.1² and gain to 20·log10(target/0.1). For each block, use **previous-block state** to compute desired gain `20*log10(target/sqrt(max(power,1e-12)))`, clamp −60…+40 dB, smooth gain with a 0.5-second time constant and limit its slew to 12 dB/s. Apply gain, then update stereo mean-square power with a 0.5-second exponential smoother. Both exponential coefficients are `exp(-96/(16000*0.5))`. It has no event labels, future window, clip peak normalization or additional buffering.

After the neural step, restore gain using the **source timestamp's** gain, not the most recently processed input gain. The live wrapper's 64-sample shift needs an equally indexed gain FIFO. That timestamp alignment is implemented in the demo script. This is level conditioning for the model, not loudness fitting or a safety limiter.

The C header was compiled with Apple clang and compared with Python over **834 real stereo blocks** at the final demo target 0.00517173: maximum gain difference **5.55e-17**, output difference **3.73e-09**. Reproducer: `verify_agc.py`. Main tables use the upstream full-waveform STFT framing; the actual 96-sample streaming demos are measured separately. A 64-zero prefix to unmodified upstream Net gives the same startup STFT grid as the streaming adapter; each final demo also checks that original-network comparison.

### Three actual ten-second listening demos

Final files are generated using **big/last.pt**, causal AGC at 0.00517173 RMS, actual per-block PyTorch state, and three different LibriSpeech speakers. Use real CIPIC held-out subjects with a **predeclared frontal speech direction** for demo clarity; no search over spatial directions or test mixtures. The earlier `out/big.onnx` remains the accepted **best.pt** export; these final demos run original PyTorch **last.pt**, and no last.pt ONNX parity/timing is claimed. Speech/siren levels are −40 LUFS, background event −45 LUFS, ambience −50 LUFS before HRTF. All three A/B/C versions in a scene share one playback gain; outputs are not independently normalized to sound louder.

| Demo | Speech SI-SNRi / SNRi dB | WAV/MP3 folder |
|---|---:|---|
| office | 8.04 / 8.25 | `out/demo/01_office/` |
| street | 7.18 / 7.71 | `out/demo/02_street/` |
| applause | 7.54 / 7.91 | `out/demo/03_applause/` |

Each folder contains exactly these requested alternatives, **10 seconds each**:

- `input_mix.wav` / `input_mix.mp3`
- `speech_only.wav` / `speech_only.mp3`
- `speech_plus_residual_minus20db.wav` / `.mp3`

WAVs are 16 kHz stereo PCM24; MP3 previews are **44.1 kHz**, 192 kb/s. `reference_speech.wav` is an additional ground-truth listening reference. `metadata.json` records source IDs, original creators/licences, full-stream metric results and common playback gain. The remix is `estimated_speech + 0.1*(original_mix-estimated_speech)`, applied to both ears; because speech is estimated, this is not a claim that every true interfering source is attenuated by precisely 20 dB. Source speech is duplicated to the two playback channels; spatial hearing is not preserved for that extracted track. No subjective listening-panel result is claimed.

Demos deliberately avoid the mini pool's TAU/MUSDB18/ESC package restrictions: LibriSpeech speech CC BY 4.0, FSD50K per-file CC BY 3.0 air conditioning/car passing/applause, CC0 siren by SamsterBirdies, and original CIPIC permission notice. `out/demo/README.md` supplies attribution and replay instructions. Their LibriSpeech sources and deliberately frontal placement make them demonstration scenes, not extra held-out paper-benchmark samples.

### Limits, failures and reproduction

GO for a **reviewable listening demonstration** using the supplied outputs and stated policy. No claim of full all-class paper reproduction, reliable siren extraction, preserved binaural localization, QNX quality/timing or a medically validated hearing aid. The original host ONNX/parity/timing results remain intact; this follow-up measures quality rather than re-running those benchmarks.

Observed setup failure: first original-source sampling hit librosa's first-use resampler/JIT **10-second timeout**, then upstream logged `audio.shape` on `None`, raising `AttributeError`. Kept `logs/quality-set-first-failure.log`; increasing only the adapter's resampling timeout to 120 seconds allowed the **same resampler and upstream generation** to complete. The raw downloader's underscore HF dataset URL failed; the documented hyphenated dataset URL succeeded. A discarded diagnostic command mistakenly imported nonexistent `src_placeholder` and produced `ModuleNotFoundError`; no measurement used it. Deprecation warnings from current TorchMetrics are retained in logs, not suppressed results. Dependencies and new asset hashes: `requirements-quality.lock.txt`, `QUALITY_SHA256SUMS.tsv`, `downloads/quality/urls.json`. Extra data downloads were ~240 MB plus modest dependencies, well below 3 GB; retained audio assets including the earlier archive are under 1 GB.

Commands from `models/` (the actual runs are logged):

```sh
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv pip install --python .venv/bin/python -r requirements-quality.lock.txt
.venv/bin/python fetch_quality.py --downloads-only
.venv/bin/python -c "import tarfile; tarfile.open('downloads/quality/mini.tar.gz').extractall('downloads/quality', filter='data')"
.venv/bin/python build_quality_set.py
.venv/bin/python build_quality_set.py --count 8 --split val --start-seed 9000 --tag calibration
.venv/bin/python fetch_quality.py
.venv/bin/python quality_eval.py > logs/quality-eval.log 2>&1
.venv/bin/python tune_agc.py > logs/agc-tuning.log 2>&1
.venv/bin/python quality_eval.py --tag tuned --policies agc_tuned --target-rms 0.003 > logs/quality-eval-tuned.log 2>&1
.venv/bin/python verify_agc.py --target-rms 0.00517173
.venv/bin/python demo_quality.py --model big --checkpoint last --target-rms 0.00517173 > logs/quality-demo-final.log 2>&1
.venv/bin/python inspect_quality_failure.py
.venv/bin/python quality_report.py
```

`fetch_quality.py --downloads-only` fetches assets before generation; the second call adds the licence ledger. Use the full sequence in `QUALITY_REPRODUCE.sh`, which handles staging in the right order. No commit was made. Files remain under `models/`.


## QNX inference route

Measured 2026-12-11 on the Apple M4 host and existing QEMU/HVF QNX 8 ARM64 guest. Production neural checkpoint remains **big/last.pt, single speech output, speech one-hot 17**. The engine receives post-AGC stereo, applies no AGC or gain restoration, and outputs mono with a 64-sample source-timestamp delay. The application owns the accepted causal RMS 0.00517173 AGC and timestamp-aligned gain FIFO.

### Exports, 500-block host parity and golden files

Both DFT-wrapped `last.pt` networks exported successfully. Exact model interfaces are `out/{big,small}-last-interface.json`; original best-checkpoint exports and accepted audio are retained. The following 500-block tests use original PyTorch FFT as reference and independent carried state for each implementation:

| Model | Audio max abs | Audio SNR dB | Worst state abs | Audio | State <=1e-4 |
|---|---:|---:|---:|---|---|
| big/last | 2.08616257e-07 | 126.365 | 6.35385513e-05 | PASS | PASS |
| small/last | 2.50525773e-07 | 117.805 | 0.00016784668 | PASS | FAIL |

`parity.py` originally classified audio alone; this task added separate `audio_pass` and `state_pass` fields and strict combined `pass`. The saved raw measurement numbers are unchanged: small's strict state failure is visible rather than hidden by an audio pass. Reviewer later explicitly accepted internal state reassociation if the long QNX audio trajectory remains accurate; that ruling and its evidence appear below.

`ref_vectors/{big,small}-last/` contains 2,000 consecutive real blocks (12 seconds), all raw little-endian float32, with per-file byte counts/SHA256 and offsets in JSON manifests. Files include raw planar microphone input, normalized planar neural input, one AGC gain per block, raw neural output, gain-restored output, aligned per-sample gain, speech embedding, initial/final native state, AGC power/gain state and gain FIFO, plus complete pipeline state snapshots. Numerical tolerance 1e-4 is not a claim of byte identity across floating-point implementations. `verify_refs.py` reverified all golden hashes, ONNX hashes and checkpoint identities.

Canonical output is PyTorch fixed DFT. Independent original-FFT comparison over all 2,000 blocks: big raw 9.66247e-8/restored 1.44381e-6; small raw 2.23517e-8/restored 3.04466e-7. No blocks or startup samples are removed. These are real microphone/source waveform blocks, not random data.

### Mac CPU timing, last checkpoints

ORT 1.32.0 CPU, 300 warmup blocks then 10,000 measured carried blocks per row. Includes Python `session.run` and all state round trips; no per-block state reset. Inputs here are the original real waveform, while C/guest timings cycle the normalized golden input. Scheduling spikes are retained; other host activity cannot be fully controlled.

| Model | Threads | p50 ms | p99 ms | max ms | Blocks >6ms |
|---|---:|---:|---:|---:|---:|
| big | 1 | 2.064916 | 3.050717 | 25.084875 | 14 |
| big | 2 | 1.554875 | 1.899129 | 10.310541 | 4 |
| small | 1 | 0.674687 | 0.794668 | 0.962875 | 0 |
| small | 2 | 0.744333 | 0.922881 | 3.337209 | 0 |

Full timings and all 10,000 samples: `out/bench-last.json`, `out/bench-last-*-ns.npy`. Big 1-thread narrowly misses the 3 ms p99 target; big 2-thread meets it. Passing p99 does not turn the larger observed maxima into a hard deadline guarantee.

### Actual QNX runtime and 10,000-block timing

Route(a) is real: official public `8.0.5/extra/aarch64/onnxruntime-1.24.4-r0.apk`, API 24, ARM64 ELF e_machine 183. Its complete ELF dependency closure was privately staged, cross-linked with the installed licensed SDP 8 compiler, and executed on `QNX noname 8.0.0 2026/10/30-09:09:47EDT QEMU_virt aarch64le`. It is not an inference from qverify's x86_64 result. Runtime packages, source identities and licences are recorded in `qnx_ort/PACKAGES.md`, `PROVENANCE.md` and `qnx_ort/packages/manifest.json`.

Guest ORT timing includes input interleaving conversion, the neural step/DFT/state bank handover and mono output copy. Two state banks and caller tensors are preallocated. ORT may allocate internally. 200 warmup blocks precede 10,000 measured blocks; normalized real inputs repeat every 2,000 blocks while state continues. All operations used the existing shared guest, only `/tmp/models/` deployment, and coordinated quiet inference windows. No guest reboot, SDK install or system package install was performed by this task. Infra separately restarted a stopped guest before these measurements; this task did not initiate that restart.

| Model | Threads | p50 ms | p99 ms | max ms | >3ms | >6ms |
|---|---:|---:|---:|---:|---:|---:|
| big | 1 | 2.214875 | 2.395042 | 6.473125 | 22 | 3 |
| big | 2 | 1.919542 | 2.028000 | 3.737416 | 3 | 0 |
| small | 1 | 0.895375 | 0.958083 | 3.060334 | 1 | 0 |
| small | 2 | 0.742625 | 0.781125 | 4.787334 | 1 | 0 |

The initial pre-stream CLI benchmark is also retained in `qnx_ort/logs/guest-bench-initial.json`. The final runner was re-timed after correcting the deployed CLI basename; final measurements above are not the best of repeated trials. Initial measurements were:

| Model | Threads | p50 ms | p99 ms | max ms |
|---|---:|---:|---:|---:|
| big | 1 | 2.217833 | 2.308708 | 8.155250 |
| big | 2 | 1.915625 | 1.966667 | 2.550833 |
| small | 1 | 0.894708 | 0.940417 | 1.632208 |
| small | 2 | 0.747958 | 0.790792 | 3.346875 |

These are guest/virtualized M4 CPU measurements, not predictions for another physical QNX device or full capture-to-playback latency. Individual maxima and misses are retained. ORT CPU initialization reports an unknown-CPU-vendor warning and many duplicate ONNX-schema registration warnings from the official package. It nevertheless loads and executes both models. Full warning/error output is retained in `qnx_ort/logs/guest-*.log`; it is not silently presented as a clean package.

### Strict state failures and continuous audio drift gate

Initial QNX ORT 2,000-block strict tests returned exit 1: big raw audio 7.26432e-8/restored 1.22190e-6 but final state 2.36511e-4; small raw 2.60770e-8/restored 4.02331e-7 but final state 1.22070e-4. Both fail the original all-state 1e-4 threshold. The reviewer explicitly ruled these internal differences acceptable only after proving flat long-stream **audio** error. We did not change or conceal the recorded state numbers.

For each model, `long_reference.py` ran PyTorch for 10,000 consecutive blocks (60 seconds), looping normalized real inputs but initializing state only once. QNX ran the same continuous sequence using the chosen thread count. Compared all 960,000 output samples and separately examined first `[0,1000)`, middle `[4500,5500)` and last `[9000,10000)` block windows. No reset occurs at source-loop boundaries.

| Model | Window | Audio max abs | Output SNR dB | RMSE |
|---|---|---:|---:|---:|
| big | first | 7.26431608e-08 | 121.460 | 2.74403871e-09 |
| big | middle | 7.07805157e-08 | 122.794 | 2.87809834e-09 |
| big | last | 6.70552254e-08 | 122.175 | 2.87389472e-09 |
| small | first | 2.56113708e-08 | 123.827 | 2.03243782e-09 |
| small | middle | 2.60770321e-08 | 124.039 | 2.37011794e-09 |
| small | last | 2.42143869e-08 | 124.252 | 2.14171529e-09 |

big: full 10,000 audio maxabs **8.56816769e-08**, SNR **121.789dB**; finalstate **0.000392913818**. Audio gate PASS.

small: full 10,000 audio maxabs **2.79396772e-08**, SNR **123.724dB**; finalstate **0.000268936157**. Audio gate PASS.

Window errors remain far below1e-4 without a growing audio-error trend. Different source energy across windows changes SNR; the retained waveform, maxabs and RMSE are the evidence. This establishes the reviewer-approved audio gate on the tested 60-second loop, not a mathematical guarantee for arbitrary stream length. `qnx_ort/logs/drift.json` pins both output trajectories and final states by SHA256. Long-stream raw files are in `ref_vectors/{big,small}-last-long/`.

### Independent C11 route

`c_infer/` implements the exact big/small networks, fixed matrix DFT/IDFT, unchanged float32 checkpoint weights and fixed speech FiLM. No external numerical library, per-block allocation or hidden neural state. Caller owns state/workspace. Binary blobs and JSON tensor/hash manifests are provided. See `c_infer/RESULTS.md` and README for detailed every-state checks, memory layout and commands.

Both models pass 2,000-block audio and final-state 1e-4 parity on Mac and QNX. Big additionally passes **every state on every real block** against original FFT PyTorch: worst state 6.96480e-5, audio 8.98726e-8. Initial default contraction failed two state checks; `-ffp-contract=off` resolved them. Disassembly showed this affects matrix intrinsics as well as scalar arithmetic, so no narrower causal explanation is asserted. All initial failures remain in logs.

| Platform | Model | p50 ms | p99 ms | max ms |
|---|---|---:|---:|---:|
| Mac | big | 4.942000 | 5.160000 | 17.487000 |
| Mac | small | 2.115000 | 2.309000 | 9.589000 |
| QNX | big | 8.061709 | 8.578875 | 18.116750 |
| QNX | small | 3.523250 | 3.837958 | 7.304667 |

All C rows are single-thread,10,000 blocks after 200 warmup. Core timing excludes the interleaved adapter and AGC/FIFO. On QNX big exceeds the 6 ms period and small misses the 3 ms headroom target. Retain C as a portable correctness fallback, not the selected production timing route.

### Deployable interface and reproduction

`qnx_ort/libai_engine_ort.so` exports exactly `ai_init(const char *model_dir)`, `ai_reset(void)`, `ai_step(const float in_stereo_interleaved[192], float out_mono[96])`. `c_infer/build/libai_engine.qnx.so` provides the same interface as a fallback. Neither applies AGC or gain restoration. Use one engine owner/caller per library instance. Reset only at stream boundaries. Failed initialization or step returns nonzero and must not be played.

ORT `model_dir/ai_engine.conf` selects `model=big|small` and `threads=1|2`; ONNX filename is `{model}-last.onnx` in that directory. The C route selects the corresponding `{model}.weights` and runs one thread. Public ORT API tests run 2,000 blocks through interleaved `ai_step`, then reset and require the first 100 outputs to match bit for bit; invalid initialization and stepping after it are rejected. Results: `qnx_ort/logs/adapter-*.log`. These API checks are distinct from the standalone runner.

Actual reproduction from `models/`:

```sh
.venv/bin/python export_onnx.py --models big small --checkpoint last
.venv/bin/python parity.py --models big small --checkpoint last --blocks 500
# Small returns a strict state failure; audio passes, and reviewer-approved long audio gate is below.
.venv/bin/python bench.py --models big small --checkpoint last --threads 1 2 --blocks 10000
.venv/bin/python generate_ref_vectors.py
python3 verify_refs.py
.venv/bin/python qnx_ort/fetch_prebuilt.py
python3 qnx_ort/generate_shapes.py
./qnx_ort/build_qnx.sh
.venv/bin/python long_reference.py
./qnx_ort/DEPLOY.sh  # existing guest only; never boots/reboots
# Reference hashes must pass before each deployment.
python3 qnx_ort/run_guest.py --phase bench
python3 qnx_ort/run_guest.py --phase stream
.venv/bin/python analyze_drift.py
python3 qnx_ort/prepare_production.py
./qnx_ort/DEPLOY.sh
python3 qnx_ort/run_guest.py --phase adapter
make -C c_infer all portable
.venv/bin/python c_infer/validate.py big --refs ref_vectors/big-last
```

The initial `qcc` probe used an incorrect licence mount and failed licence check (exit 129); a corrected read-only cache probe stalled/failed. A private writable copy of the existing licensed cache plus read-only SDK allowed normal cross-compilation. `qcc --version` is not the supported target-list probe; `qcc -V` works. Initial ORT linking lacked an unversioned dev symlink; linking the explicit runtime SONAME resolved it, and the downloader now retains dangling-in-package symlinks before combining packages. First long-stream command reached the old guest CLI basename and exited 2; replacing the exact executed basename fixed deployment. Logs retain each failure. No successful full ORT source build is claimed: route(a) works, so route(b)'s inspected source-build recipe was not run. Details and staged-install restrictions are in `qnx_ort/README.md`.

All new source, logs, models and packages remain under `models/`; no commits. Package downloads were 18.1 MB plus small source clones and headers, comfortably inside the requested budget. `QNX_SHA256SUMS.tsv` records the final artifact snapshot and excludes private licence material.

### Route recommendation

**big/last.pt: official QNX ORT 1.24.4, 2 threads**, measured guest p99 **2.028000 ms**, 10,000-block continuous audio gate PASS. Config/model folder: `qnx_ort/production/big/`.

**small/last.pt: official QNX ORT 1.24.4, 2 threads**, measured guest p99 **0.781125 ms**, 10,000-block continuous audio gate PASS. Config/model folder: `qnx_ort/production/small/`.

Use the ORT route for production integration of the selected big speech checkpoint and the optional small checkpoint. `qnx_ort/production.tar` contains the runtime closure, engine library, both model folders/configs and selection manifest, with no private licence files. C remains the dependency-light numerical fallback. This is a GO for QNX inference integration on this tested guest; full audio transport, scheduling under app load, actual target-device latency and hearing quality remain separate integration measurements.
