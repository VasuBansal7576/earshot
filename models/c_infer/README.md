# Exact Aurchestra C11 streaming inference

This directory implements production `big/checkpoints/last.pt` and optional
`small/checkpoints/last.pt`, speech one-hot class **17**, 16 kHz stereo planar
96 samples in, mono 96 samples out. There is no retraining, quantization,
pruning, replacement learned tensor, external inference runtime, FFT library,
BLAS, Accelerate, or per-block allocation. Source and generated artifacts here
are independent of the ONNX route. `RESULTS.md` records measured limits.

The implementation follows `../common.py:StreamingStep`: concatenate 160 past
samples and 96 current samples, fixed 256-point real DFT matrices, learned
convolution, first layer norm, five speech-conditioned FiLM layers, six blocks
with bidirectional frequency LSTM and causal time LSTM, transposed convolution,
fixed inverse DFT, synthesis window, and overlap-add. Small also executes the
learned frequency compression/decompression including the four output-padding
bins. Layer norm epsilon is 1e-5; gate order is i,f,g,o; both LSTM biases are
included. All state tensors use upstream tensor order, including c0 before h0.

## Host build and reproduction

From this directory:

```sh
../.venv/bin/python export_weights.py
make all
../.venv/bin/python validate.py big --random 500
../.venv/bin/python validate.py small --random 500
../.venv/bin/python validate.py big --refs ../ref_vectors/big-last
../.venv/bin/python validate.py small --refs ../ref_vectors/small-last
../.venv/bin/python validate.py big --real 2000
../.venv/bin/python check_api.py
../.venv/bin/python check_adapter.py
build/earshot_cli validate big.weights ../ref_vectors/big-last
build/earshot_cli validate small.weights ../ref_vectors/small-last
build/earshot_cli bench big.weights ../ref_vectors/big-last/network_input.f32 10000 200
build/earshot_cli bench small.weights ../ref_vectors/small-last/network_input.f32 10000 200
make portable
```

The native build uses clang `-O3 -ffp-contract=off -std=c11`, libm and, on AArch64, NEON float
intrinsics for matrix/vector multiplication. It does not enable fast-math.
Disabling implicit contraction preserves separate multiply/add rounding.
The NEON matrix intrinsics also follow this compiler policy; the final Mac
binary contains no fused multiply/add instructions. The flag resolved observed
long-stream state differences; its individual arithmetic effects were not isolated.
`EAR_NO_NEON` compiles the same engine as portable scalar C11. The shared
library target is named `.dylib` on this host; the executable has no dependency
on that shared library. Benchmark runs are single-threaded, 200 carried warmup
blocks followed by 10,000 carried measured blocks, cycling the 2,000 real input
blocks five times without resetting state. Allocation and file I/O occur before
timing. Each time is one whole neural step, including fixed DFTs, state update,
and overlap-add. AGC and device I/O are outside this core's timing.

`validate.py` verifies checkpoint identity, every reference file SHA-256,
embedding, and full JSON state layout before reading raw vectors. It records
maximum absolute audio difference across all 2,000 blocks, the final state
difference for each tensor, and restored audio using the canonical aligned gain
file. It does not claim intermediate real-audio state comparisons when only
initial/final state is available. The random check and `--real 2000` compare every state on
every block with both original PyTorch FFT and fixed-DFT StreamingStep. A
threshold miss exits nonzero and is retained in the JSON report. The standalone
C CLI expects the published manifest's fixed filenames and raw format; verify
the manifest and hashes with the Python driver before transporting those files.

## Public API and ownership

`earshot.h` exposes size queries, `ear_init`, `ear_reset`, and `ear_step`.
Allocate model storage of `ear_model_bytes()` once, load the blob into storage
aligned for float32, call `ear_init`, then allocate `ear_state_floats()` float32
values and `ear_workspace_bytes()` bytes. Ordinary malloc/calloc has sufficient
alignment. Keep the immutable blob and model alive for the stream. Reset zeros
all neural states. Pass input as `[left[96], right[96]]`, not interleaved.

```c
/* Blob loading and all allocations happen before starting the audio callback. */
void *model_storage = calloc(1, ear_model_bytes());
if (ear_init(model_storage, ear_model_bytes(), blob, blob_bytes)) abort();
EarModel *m = model_storage;
float *s = calloc(ear_state_floats(m), sizeof(float));
void *work = malloc(ear_workspace_bytes(m));
ear_reset(m, s);
/* Repeated real-time call; no allocations in ear_step. */
ear_step(m, planar_normalized_stereo, s, mono_output, s, work);
```

Input/output state can be the same pointer or entirely disjoint buffers.
Partial overlaps are unsupported. Audio, workspace and state must be disjoint;
each concurrent stream requires independent state and workspace. Immutable
model and blob may be shared. Every neural state is supplied in/out, including
audio history, conv/deconv histories, each layer's c/h, and interleaved
`istft_buf[160][2]`. The exact offsets are in each weights JSON and match the
parent reference manifest. No hidden neural state exists in the model object.

AGC remains the caller's responsibility: normalize microphone input with the
production target 0.00517173, 0.5 s smoothing and 12 dB/s limit (`../agc.h`).
Its reference header takes **interleaved** audio, so transpose its result before
`ear_step`. For gain restoration, join the previous 64 gain samples with 96
copies of the current gain, divide neural output by the first 96 values, and
retain the last 64 as the next FIFO. Startup delay and gain timestamps must be
preserved. The standalone neural API does not create pipeline AGC state.

`ai_engine.{h,c}` provides the exact parent integration API: `ai_init(model_dir)`,
`ai_reset()`, and `ai_step(interleaved192,mono96)`. It defaults to production big
and reads optional `model_dir/ai_engine.conf` with `model=big` or `model=small`.
It loads `model_dir/<model>.weights` or `model_dir/c_infer/<model>.weights`, allocates only
at initialization, transposes each input block, and invokes the same core.
It does **not** apply AGC or restore gains. The parent audio runner owns those
operations. The adapter is a single instance for one calling thread; the lower
level `ear_*` API supports multiple independent streams. Other configuration
keys, including the ORT route's `threads`, are ignored: C always uses one thread.
Invalid model values or malformed configuration lines fail initialization.
Nonfinite input is
rejected, and a failed initialization preserves any previously valid instance.
`check_adapter.py` compares 100 real blocks bit-for-bit with the planar core,
then checks both config selections, reset, and invalid settings;
that adapter-only equality does not imply bitwise equality with PyTorch.

## Blob format and provenance

The exporter uses `common.load_model(name,'last')`, which explicitly calls
`torch.load(...,weights_only=True)` and `load_state_dict(...,strict=True)`.
`{big,small}.weights.json` records checkpoint SHA-256, blob SHA-256, tensor names,
shapes, offsets, and native state layout. All learned float32 tensors are
serialized unchanged, with extra transposed copies for matrix access. Those
copies change storage layout only. The fixed DFT and inverse DFT matrices and
synthesis window come directly from `StreamingStep`. FiLM initialization
selects weight column 17 and adds its learned bias, equivalent to the fixed
one-hot input. The label cannot be changed at runtime.

Blob v1 uses little-endian IEEE754 float32 and integer fields. A 64-byte header
contains magic `EARC11\0\0`, ten u32 values (version,C,H,L,K,F,tensor_count,
payload_floats,payload_byte_offset,state_floats), and 16 reserved bytes. Each
160-byte descriptor holds NUL-padded name[112], u32 rank, u32 dims[5], u64
float offset from payload, u64 count, and 8 reserved bytes. Payload follows all
descriptors. The loader checks dimensions, lengths, required counts, and tensor
ranges; deployment must verify the manifest SHA-256 separately. It does not
embed a cryptographic hash implementation. Big-endian hosts are rejected.

The upstream source/weight licence remains applicable; this export does not
grant new rights to those artifacts. This directory introduces no third-party
C library. Check the project provenance before redistributing learned weights.

## QNX 8.0 AArch64

Use the licensed Linux x86_64 host SDK, not the macOS clang. From an SDK-ready
Linux host/container, source the SDK environment, enter this directory, then:

```sh
. /opt/qnx800/qnxsdp-env.sh
make qnx
file build/earshot_cli.qnx
```

Equivalent compile command:

```sh
qcc -Vgcc_ntoaarch64le -O3 -ffp-contract=off -std=c11 -Wall -Wextra -Wpedantic \
  earshot.c cli.c -o build/earshot_cli.qnx -lm
```

Only source, blob, reference vectors and target executable need transfer. Run
the same `validate` and `bench` commands on QNX. Portable C11 baseline:
append `-DEAR_NO_NEON`; AArch64 NEON is otherwise selected automatically.
No QNX or SDK files need modification. A successful cross-compile alone does
not establish QNX runtime parity, scheduling safety, or target p99 latency.

In this workspace, `../.venv/bin/python build_qnx.py` uses the existing
`earshot-qnx-host:22.04` image and `colima-earshot` Docker context. It mounts
`~/qnx800` read-only and the parent's already-prepared private licensing copy
at `../qnx_ort/license-private` read/write, as authorized for compiler use.
It never renders licence contents or modifies the SDK, and stops its owned
build container on a bounded timeout. The original read-only licensing attempt
stalled; the authorized private writable copy compiled successfully.

`run_qnx.py deploy`, `run_qnx.py validate`, and `run_qnx.py bench` use the
existing strict-known-host SSH configuration and deploy only under
`/tmp/models/c_infer`. They do not reboot, install packages, or alter services.
Coordinate a quiet host/guest timing window before `bench`. Guest benchmark
results describe this QEMU AArch64 guest on the M4, not a different physical
QNX device. Logs and build results remain in this directory.
