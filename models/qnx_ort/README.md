# QNX 8 ARM64 ONNX Runtime route

This directory privately stages the official public QNX APK runtime; it does not
install packages on the guest or change the SDK. All deployment is under
`/tmp/models/ort/`. The shared guest must never be rebooted by these scripts.

## Reproduce

From `models/`, with the existing licensed SDK and Docker host ready:

```sh
.venv/bin/python qnx_ort/fetch_prebuilt.py
python3 qnx_ort/generate_shapes.py
python3 verify_refs.py
./qnx_ort/build_qnx.sh
./qnx_ort/DEPLOY.sh
```

`build_qnx.sh` mounts the SDK read-only. This session made a private copy of the
already provisioned licence directory in `qnx_ort/license-private/`, used only
as the container's writable `~/.qnx` cache. It is ignored and must never be
published. The script neither fetches a licence nor modifies infra's licensed
files. `qcc --version` was an unsuccessful probe; `qcc -V` lists targets and
normal `qcc -Vgcc_ntoaarch64le` compilation succeeds.

SDK: `/Users/vasu/qnx800`. Docker: `colima-earshot`, linux/amd64,
`earshot-qnx-host:22.04`. Actual C API/header and library are both 1.24.4/API24.
`ort_runner.qnx` and `libai_engine_ort.so` are real ARM64 QNX ELF files.

Guest invocation (after copying the bundle, models and references):

```sh
cd /tmp/models/ort
export LD_LIBRARY_PATH=/tmp/models/ort/lib
./ort_runner validate big-last.onnx big refs/big-last 1
./ort_runner validate small-last.onnx small refs/small-last 1
./ort_runner bench big-last.onnx big refs/big-last 2 10000
./ort_runner stream big-last.onnx big refs/big-last 2 big-long.f32 10000
```

`validate` returns failure if any raw audio, gain-restored audio or final-state
absolute error exceeds 1e-4. Initial strict state failures are deliberately
retained. Reviewer subsequently accepted state reassociation if 10,000-block
windowed audio error shows no drift. `stream` never resets between repeats of
the 2,000 input blocks and saves the actual final state alongside its output.
`long_reference.py` computes the corresponding continuous PyTorch trajectory.

The benchmark uses preallocated caller tensors and two state banks; each step
includes interleaved-to-planar conversion, ORT execution, bank swap and mono
output copy. Input file reads and 200 warmup blocks are outside timing. The
2000-block validation does not discard startup. ORT can allocate internally;
this is not a claim of an allocation-free ORT runtime.

## Engine interface

`ai_engine.h` exactly matches the application's three function declarations.
The shared library exports `ai_init`, `ai_reset`, `ai_step`. Input is already
AGC normalized interleaved stereo; the engine applies neither AGC nor gain
restoration. Mono output has the model's 64-sample timestamp delay. A session
is stateful and has one owning caller thread. Initialization may allocate;
reset clears neural state between streams.

`ai_init(model_dir)` reads optional `model_dir/ai_engine.conf`:

```ini
model=big
threads=2
```

Supported models are `big` and `small`, thread counts 1 and 2. Files are
`big-last.onnx` or `small-last.onnx` in the same directory. Missing config uses
big/2; invalid entries fail initialization. `ai_reset()` never re-reads config.
All needed runtime libraries must be discoverable before process startup.

## Packages, licence and source fallback

`PACKAGES.md` and `packages/manifest.json` record exact URLs, byte counts,
SHA256s and APKINDEX licence declarations for the whole ELF dependency closure.
The ORT runtime itself declares MIT. The bundle has additional Apache-2.0,
BSD-3-Clause, ICU, Zlib and GPL/LGPL-declared components; its licence must not be
described as uniformly MIT. Existing QNX base libraries are SDK/guest supplied.
The pinned ORT source licence text is in `downloads/onnxruntime-LICENSE`.
No package-signature validation is claimed by this custom downloader; recorded
SHA256s pin the bytes fetched for reproduction.

Recipe inspected: qnx-ports/build-files commit
`445c4026dfc3abe0b2314355bb974073829e0484`, ports/onnxruntime. Its source branch
qnx-v1.23.2 currently resolves to
`1fd5b38211fc88d07fff8dbd0fe183aaa312469e`. The recipe recommends Linux and
32GB when using full host concurrency. Its default install modifies the SDK;
that default was not run. An isolated source build must build muslflt,
googletest, benchmark, abseil-cpp, re2, protobuf, flatbuffers and eigen first,
then use `make -C build-files/ports/onnxruntime/nto-aarch64-le install JLEVEL=2
INSTALL_ROOT_nto="$PWD/stage" USE_INSTALL_ROOT=true` with all dependencies
similarly staged and QNX_PROJECT_ROOT pointing to the source checkout.
The source-build route was not run because the official ARM64 prebuilt loads
and executes both networks. No source-build success is claimed.

qverify at `57d3aca733fab442799ffa61c18958c48f6231fa` corroborates this public
package approach, but its demonstrated target is x86_64 QNX8. Its own code is
Apache-2.0; the SONAME mapping in our fetcher is attributed there. Our ARM64
claim comes from APK architecture, ELF e_machine183, and actual guest runs.
The Valiant Joy Devpost entry describes Qualcomm QCS6490/AI Hub performance;
no QNX runtime/build evidence was found there. It is not used as QNX proof.
