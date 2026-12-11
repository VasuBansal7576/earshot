# C11 inference results

Measured on Apple M4; macOS-26.2-arm64-arm-64bit. Guest: `QNX noname 8.0.0 2026/10/30-09:09:47EDT QEMU_virt aarch64le`.

Production big is numerically validated on Mac and QNX, but misses the requested 3 ms p99 compute target on both. In this QNX guest it also exceeds the 6 ms audio block period. Retain this implementation as a portable correctness fallback; do not select production big C for the real-time lane based on these measurements. Small meets 3 ms on Mac but misses it in this QNX guest. Small is optional and does not replace the selected production checkpoint.

## Carried-state timing

All rows: single thread, 200 carried warmup blocks, 10,000 carried measured blocks, same 2,000 real normalized blocks cycled continuously. No reset between blocks. Timing covers the neural core, fixed DFT/IDFT, history/state update and synthesis. It excludes allocation, file I/O, input layout adapter, AGC, gain restoration, and device I/O. Quiet windows were coordinated with the parent; no second inference workload was run concurrently. Scheduler interruptions remain included. No hard real-time guarantee is inferred.

| Platform | Checkpoint | p50 ms | p99 ms | max ms | 3 ms p99 |
|---|---|---:|---:|---:|---|
| Mac clang | big/last.pt | 4.942000 | 5.160000 | 17.487000 | FAIL |
| Mac clang | small/last.pt | 2.115000 | 2.309000 | 9.589000 | PASS |
| QNX qcc | big/last.pt | 8.061709 | 8.578875 | 18.116750 | FAIL |
| QNX qcc | small/last.pt | 3.523250 | 3.837958 | 7.304667 | FAIL |

Mac compiler: Apple clang 17.0.0. Build flags: `-O3 -ffp-contract=off -std=c11`; libm only, explicit AArch64 NEON matrix accumulators. QNX compiler: licensed SDP 8.0 `qcc -Vgcc_ntoaarch64le`, same flags. This is the existing QEMU AArch64 QNX guest on the M4; timings do not predict another physical QNX device.

## Numerical parity

Reference identity and every file SHA-256 were verified against the parent JSON manifest before validation. Checkpoint is `last.pt`, speech one-hot index 17. Threshold is maximum absolute error <= 1e-4 for audio and neural state. Floating-point equality across math implementations is not claimed.

| Platform | Checkpoint | 2,000-block audio maxabs | final state maxabs | result |
|---|---|---:|---:|---|
| Mac | big/last.pt | 3.655441105e-08 | 2.288818359e-05 | PASS |
| QNX | big/last.pt | 2.98023224e-08 | 2.67028809e-05 | PASS |
| Mac | small/last.pt | 2.607703209e-08 | 4.959106445e-05 | PASS |
| QNX | small/last.pt | 2.23517418e-08 | 5.34057617e-05 | PASS |

Mac gain-restored output maxabs, using the canonical timestamp-aligned gain vector: big 6.295740604e-07, small 3.576278687e-07. The neural API does not apply AGC; the parent runner owns production AGC and 64-sample gain FIFO.

Big also checked **every neural state on every one of the 2,000 real blocks** against original PyTorch `StreamingStep(direct=True)`: worst audio 8.987262845e-08, worst state 6.964802742e-05, both PASS. Against PyTorch fixed DFT: worst audio 3.655441105e-08, worst state 4.517287016e-05, both PASS. This stronger check is separate from the parent files, which provide initial and final states only.

Both models also passed 500 carried random blocks (seed 42, RMS approximately 0.005), comparing every state and output against both original FFT and fixed DFT PyTorch. Exact per-state maxima are in `logs/{big,small}_random_parity.json`.

Initial default compiler contraction produced a big real final-state error 1.220703125e-4 and a small random state error 1.14440918e-4. Those were failures, not accepted approximations. Using `-ffp-contract=off` resolved them. This affects both elementwise operations and matrix accumulators; the final Mac binary has no fused multiply/add instructions. Individual arithmetic causes were not isolated. The initial big/small real reports are retained as `logs/*_ref_parity.initial.json`; final reports use the required flag. Do not silently remove `-ffp-contract=off`.

## Delivered interfaces and artifacts

- `earshot.h`, `earshot.c`: caller-owned model storage, immutable borrowed weights, reset, explicit neural state in/out, caller workspace, planar 2x96 input and 96 mono output. No per-block allocation. All native state sections match the JSON manifests.
- `ai_engine.h`, `ai_engine.c`: exact parent three-function API, post-AGC interleaved input, mono output delayed 64 samples, no AGC or gain restoration. Optional `ai_engine.conf`: `model=big|small`, default big. Other route keys such as `threads` are ignored; C always runs one thread.
- `export_weights.py`, `big.weights`, `small.weights`, and matching `.weights.json`: strict checkpoint load with `weights_only=True`; unchanged learned tensors plus transposed storage copies and exact fixed DFT/window tensors. SHA identities, format and full offsets recorded.
- `cli.c`, `Makefile`, `build/earshot_cli`, `build/earshot_cli.qnx`, `build/libai_engine.qnx.so`: native/target CLI and target adapter.
- `validate.py`, `check_api.py`, `check_adapter.py`: reference/hash/parity, state alias/resume/reset, and integration API checks. Adapter interleaving matches planar core exactly; both model config selections and invalid config handling checked.
- `build_qnx.py`, `run_qnx.py`: bounded licensed cross-build, scoped deployment, validation and benchmark reproduction.
- `README.md`: host/QNX commands, public API, AGC integration, blob format and ownership.
- `logs/environment.json`: source, checkpoint/blob manifests, executable/library hashes and toolchain identity.

State memory is 436,000 bytes for big, 419,488 for small. Caller workspace is 137,880 bytes; model descriptor is 2,928 bytes. Blob sizes are 4,470,440 bytes big and 3,779,816 bytes small, shareable across streams. Stack temporaries are bounded. No external runtime, BLAS, Accelerate, FFT library, worker thread, quantization, or retraining is used. `make portable` disables explicit NEON and compiles the pure C11/libm baseline; the full recorded timing and long-stream parity measurements above use the default NEON kernel.

## QNX evidence and boundaries

Cross-build and execution both succeeded. The original read-only licensing mount stalled without a compiler diagnostic and was stopped after roughly three minutes. The parent-authorized existing private writable licensing copy resolved compilation; SDK mounts remained read-only. No licence contents were rendered. Compiler output is retained in `logs/qnx-build*.log`.

Guest files are restricted to `/tmp/models/c_infer`; host source, logs and build artifacts are restricted to this directory. No SDK/infra source, package, service, boot configuration, or reference vector was modified. No guest reboot, project commit, or subagent was used.

QNX raw validation confirms core audio and final neural state only. Restored gain output was checked on Mac using the published aligned gain vector; the C neural core deliberately leaves the causal AGC pipeline to the parent. There is no claim of microphone capture/playback, end-to-end device latency, production scheduling safety, or numerical bounds beyond the tested sequences. Further performance work would need another measured validation cycle, not a changed latency claim.
