#!/usr/bin/env python3
"""Append the measured QNX route report from retained artifacts."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
read=lambda p:json.loads((ROOT/p).read_text())
parity=read('out/parity-last.json');host=read('out/bench-last.json');guest=read('qnx_ort/logs/guest-bench.json');drift=read('qnx_ort/logs/drift.json');sel=read('qnx_ort/production/selection.json')
parts=['''

## QNX inference route

Measured 2026-12-11 on the Apple M4 host and existing QEMU/HVF QNX 8 ARM64 guest. Production neural checkpoint remains **big/last.pt, single speech output, speech one-hot 17**. The engine receives post-AGC stereo, applies no AGC or gain restoration, and outputs mono with a 64-sample source-timestamp delay. The application owns the accepted causal RMS 0.00517173 AGC and timestamp-aligned gain FIFO.

### Exports, 500-block host parity and golden files

Both DFT-wrapped `last.pt` networks exported successfully. Exact model interfaces are `out/{big,small}-last-interface.json`; original best-checkpoint exports and accepted audio are retained. The following 500-block tests use original PyTorch FFT as reference and independent carried state for each implementation:

| Model | Audio max abs | Audio SNR dB | Worst state abs | Audio | State <=1e-4 |
|---|---:|---:|---:|---|---|
''']
for r in parity:parts.append(f"| {r['model']}/last | {r['max_abs_onnx_vs_original_torch']:.9g} | {r['snr_db_onnx_vs_original_torch']:.3f} | {r['max_abs_all_states']:.9g} | {'PASS' if r['audio_pass'] else 'FAIL'} | {'PASS' if r['state_pass'] else 'FAIL'} |\n")
parts.append('''
`parity.py` originally classified audio alone; this task added separate `audio_pass` and `state_pass` fields and strict combined `pass`. The saved raw measurement numbers are unchanged: small's strict state failure is visible rather than hidden by an audio pass. Reviewer later explicitly accepted internal state reassociation if the long QNX audio trajectory remains accurate; that ruling and its evidence appear below.

`ref_vectors/{big,small}-last/` contains 2,000 consecutive real blocks (12 seconds), all raw little-endian float32, with per-file byte counts/SHA256 and offsets in JSON manifests. Files include raw planar microphone input, normalized planar neural input, one AGC gain per block, raw neural output, gain-restored output, aligned per-sample gain, speech embedding, initial/final native state, AGC power/gain state and gain FIFO, plus complete pipeline state snapshots. Numerical tolerance 1e-4 is not a claim of byte identity across floating-point implementations. `verify_refs.py` reverified all golden hashes, ONNX hashes and checkpoint identities.

Canonical output is PyTorch fixed DFT. Independent original-FFT comparison over all 2,000 blocks: big raw 9.66247e-8/restored 1.44381e-6; small raw 2.23517e-8/restored 3.04466e-7. No blocks or startup samples are removed. These are real microphone/source waveform blocks, not random data.

### Mac CPU timing, last checkpoints

ORT 1.32.0 CPU, 300 warmup blocks then 10,000 measured carried blocks per row. Includes Python `session.run` and all state round trips; no per-block state reset. Inputs here are the original real waveform, while C/guest timings cycle the normalized golden input. Scheduling spikes are retained; other host activity cannot be fully controlled.

| Model | Threads | p50 ms | p99 ms | max ms | Blocks >6ms |
|---|---:|---:|---:|---:|---:|
''')
for r in host:parts.append(f"| {r['model']} | {r['threads']} | {r['p50_ms']:.6f} | {r['p99_ms']:.6f} | {r['max_ms']:.6f} | {r['over_6ms']} |\n")
parts.append('''
Full timings and all 10,000 samples: `out/bench-last.json`, `out/bench-last-*-ns.npy`. Big 1-thread narrowly misses the 3 ms p99 target; big 2-thread meets it. Passing p99 does not turn the larger observed maxima into a hard deadline guarantee.

### Actual QNX runtime and 10,000-block timing

Route(a) is real: official public `8.0.5/extra/aarch64/onnxruntime-1.24.4-r0.apk`, API 24, ARM64 ELF e_machine 183. Its complete ELF dependency closure was privately staged, cross-linked with the installed licensed SDP 8 compiler, and executed on `QNX noname 8.0.0 2026/10/30-09:09:47EDT QEMU_virt aarch64le`. It is not an inference from qverify's x86_64 result. Runtime packages, source identities and licences are recorded in `qnx_ort/PACKAGES.md`, `PROVENANCE.md` and `qnx_ort/packages/manifest.json`.

Guest ORT timing includes input interleaving conversion, the neural step/DFT/state bank handover and mono output copy. Two state banks and caller tensors are preallocated. ORT may allocate internally. 200 warmup blocks precede 10,000 measured blocks; normalized real inputs repeat every 2,000 blocks while state continues. All operations used the existing shared guest, only `/tmp/models/` deployment, and coordinated quiet inference windows. No guest reboot, SDK install or system package install was performed by this task. Infra separately restarted a stopped guest before these measurements; this task did not initiate that restart.

| Model | Threads | p50 ms | p99 ms | max ms | >3ms | >6ms |
|---|---:|---:|---:|---:|---:|---:|
''')
for r in guest:parts.append(f"| {r['model']} | {r['threads']} | {r['p50_ms']:.6f} | {r['p99_ms']:.6f} | {r['max_ms']:.6f} | {r['over_3ms']} | {r['over_6ms']} |\n")
parts.append('\nThe initial pre-stream CLI benchmark is also retained in `qnx_ort/logs/guest-bench-initial.json`. The final runner was re-timed after correcting the deployed CLI basename; final measurements above are not the best of repeated trials. Initial measurements were:\n\n| Model | Threads | p50 ms | p99 ms | max ms |\n|---|---:|---:|---:|---:|\n')
for r in read('qnx_ort/logs/guest-bench-initial.json'):parts.append(f"| {r['model']} | {r['threads']} | {r['p50_ms']:.6f} | {r['p99_ms']:.6f} | {r['max_ms']:.6f} |\n")
parts.append('''
These are guest/virtualized M4 CPU measurements, not predictions for another physical QNX device or full capture-to-playback latency. Individual maxima and misses are retained. ORT CPU initialization reports an unknown-CPU-vendor warning and many duplicate ONNX-schema registration warnings from the official package. It nevertheless loads and executes both models. Full warning/error output is retained in `qnx_ort/logs/guest-*.log`; it is not silently presented as a clean package.

### Strict state failures and continuous audio drift gate

Initial QNX ORT 2,000-block strict tests returned exit 1: big raw audio 7.26432e-8/restored 1.22190e-6 but final state 2.36511e-4; small raw 2.60770e-8/restored 4.02331e-7 but final state 1.22070e-4. Both fail the original all-state 1e-4 threshold. The reviewer explicitly ruled these internal differences acceptable only after proving flat long-stream **audio** error. We did not change or conceal the recorded state numbers.

For each model, `long_reference.py` ran PyTorch for 10,000 consecutive blocks (60 seconds), looping normalized real inputs but initializing state only once. QNX ran the same continuous sequence using the chosen thread count. Compared all 960,000 output samples and separately examined first `[0,1000)`, middle `[4500,5500)` and last `[9000,10000)` block windows. No reset occurs at source-loop boundaries.

| Model | Window | Audio max abs | Output SNR dB | RMSE |
|---|---|---:|---:|---:|
''')
for r in drift:
 for w in r['windows']:parts.append(f"| {r['model']} | {w['window']} | {w['max_abs']:.9g} | {w['snr_db']:.3f} | {w['rmse']:.9g} |\n")
for r in drift:parts.append(f"\n{r['model']}: full 10,000 audio maxabs **{r['max_abs']:.9g}**, SNR **{r['snr_db']:.3f}dB**; finalstate **{r['final_state_max_abs']:.9g}**. Audio gate {'PASS' if r['audio_pass'] else 'FAIL'}.\n")
parts.append('''
Window errors remain far below1e-4 without a growing audio-error trend. Different source energy across windows changes SNR; the retained waveform, maxabs and RMSE are the evidence. This establishes the reviewer-approved audio gate on the tested 60-second loop, not a mathematical guarantee for arbitrary stream length. `qnx_ort/logs/drift.json` pins both output trajectories and final states by SHA256. Long-stream raw files are in `ref_vectors/{big,small}-last-long/`.

### Independent C11 route

`c_infer/` implements the exact big/small networks, fixed matrix DFT/IDFT, unchanged float32 checkpoint weights and fixed speech FiLM. No external numerical library, per-block allocation or hidden neural state. Caller owns state/workspace. Binary blobs and JSON tensor/hash manifests are provided. See `c_infer/RESULTS.md` and README for detailed every-state checks, memory layout and commands.

Both models pass 2,000-block audio and final-state 1e-4 parity on Mac and QNX. Big additionally passes **every state on every real block** against original FFT PyTorch: worst state 6.96480e-5, audio 8.98726e-8. Initial default contraction failed two state checks; `-ffp-contract=off` resolved them. Disassembly showed this affects matrix intrinsics as well as scalar arithmetic, so no narrower causal explanation is asserted. All initial failures remain in logs.

| Platform | Model | p50 ms | p99 ms | max ms |
|---|---|---:|---:|---:|
''')
for platform,stem in [('Mac','host'),('QNX','qnx')]:
 for model in ['big','small']:
  r=read(f'c_infer/logs/{model}_{stem}_bench.json');parts.append(f"| {platform} | {model} | {r['p50_ms']:.6f} | {r['p99_ms']:.6f} | {r['max_ms']:.6f} |\n")
parts.append('''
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

''')
for r in sel:parts.append(f"**{r['model']}/last.pt: official QNX ORT 1.24.4, {r['threads']} threads**, measured guest p99 **{r['guest_p99_ms']:.6f} ms**, 10,000-block continuous audio gate PASS. Config/model folder: `qnx_ort/production/{r['model']}/`.\n\n")
parts.append('''Use the ORT route for production integration of the selected big speech checkpoint and the optional small checkpoint. `qnx_ort/production.tar` contains the runtime closure, engine library, both model folders/configs and selection manifest, with no private licence files. C remains the dependency-light numerical fallback. This is a GO for QNX inference integration on this tested guest; full audio transport, scheduling under app load, actual target-device latency and hearing quality remain separate integration measurements.
''')
p=ROOT/'REPORT.md';text=p.read_text();marker='\n\n## QNX inference route\n';text=text.split(marker)[0];p.write_text(text+''.join(parts))
