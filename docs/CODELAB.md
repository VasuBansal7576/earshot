# Put a neural network in a 6 ms audio loop on QNX 8.0

You will run Earshot, stop the process producing speech estimates and check whether the audio process kept delivering data. All playback in this exercise is muted. A supplied six-second kitchen recording provides every input sample. Allow about 15 minutes with a prepared guest.

## 1. Decide who can delay whom

At 16 kHz, 96 frames last 6 milliseconds. If an audio callback blocks on a neural network, a slow model can take the sound with it. Give one process ownership of the output buffer. Let two workers publish candidates tagged with an input ID and completion timestamp.

In [io.c](../qnx/src/io.c), a kernel timer sends pulses to a FIFO 61 thread. The next tick releases the previous block to the output process. Look at [out.c](../qnx/src/out.c). It is a FIFO 62 process and has no blocking wait for an inference result. Its decision in pseudocode is

```text
deadline = input.arrival + 6 ms
if BIG has this input ID and finished by deadline, use BIG
else if SMALL has this input ID and finished by deadline, use SMALL
else use delayed stereo input
crossfade on a change, apply the alarm override, fit and limit
```

A worker result can be late even if it was ready when the output thread eventually woke. Comparing to the input timestamp keeps that distinction visible. The [ladder](../core/ladder.c) delays the raw path by 64 samples for alignment. The optional FIR contributes 110 more samples. These are signal delays in addition to transport and scheduling.

## 2. Start a private development guest

Use an Apple Silicon Mac with the [licensed QNX host, QEMU/HVF, standard image inputs and verified SSH key](../BUILD.md). From the repository root run

```sh
make setup
curl -fsS http://127.0.0.1:7001/stats
```

If you already had earlier Earshot services active, finish any existing recording and run `make deploy` to replace them on your own development guest. Check for `onnxruntime`, `core_real`, a main worker PID and a separate small worker PID. Keep control ports on loopback. Do not use a shared or production target for this exercise.

## 3. Record a baseline

```sh
world/.venv/bin/python qnx/acceptance.py --name tutorial-clean --seconds 12 \
  --wav site/listen/kitchen.wav
```

The bridge repeats the input to fill 12 seconds. The folder `bridge/out/tutorial-clean` contains input, output, sequence timing and a summary. The expected result is 2,000 returned packets. An exact-zero block here means that all 192 output samples are zero. This particular source has continuous background sound. A quiet gap in arbitrary speech could be perfectly legitimate.

## 4. Stop the main worker in the middle of a recording

```sh
make trace
```

[The capture script](../qnx/kill_trace.py) invokes `tracelogger` in the guest and writes `kill_ai` to the QNX resource manager at `/dev/earshot/chaos`. The [fault injector](../qnx/src/chaos.c) signals the registered AI worker. The [supervisor](../qnx/src/supervisor.c) starts a replacement. The replacement must build new recurrent history, including four warm-up blocks. Neither the supervisor nor the browser writes audio.

Open `Listen.command` and follow **Follow a second crash across four CPUs**. Move the time slider past zero. The request and the kernel thread death are distinct events. Each dot represents one completed output block. Inspect the source sequence and output choice around the transition. You may see SMALL or RAW even before the kill on a busy host.

For independent inspection, import [crash_kernel.json](evidence/full/crash_kernel.json) in a Chrome trace viewer. The [converter](../qnx/kernel_trace.py) pairs dispatch records with the next observed scheduling boundary on the same CPU. It aligns timestamps using a [cycle counter calibration](../qnx/src/clock.c). Gaps in the filtered thread rows can contain unrelated OS activity.

## 5. Check the stream independently

```sh
world/.venv/bin/python - <<'PY'
import json, numpy as np, soundfile as sf
from pathlib import Path
d = Path("bridge/out/kill-trace")
s = json.loads((d/"summary.json").read_text())
x, sr = sf.read(d/"out.wav", always_2d=True)
assert sr == 16000 and x.shape == (1400*96, 2)
assert s["received"] == 1400 and s["seq_errors"] == 0
assert np.isfinite(x).all()
print("all-zero blocks", int((abs(x.reshape(-1,192)).max(axis=1) == 0).sum()))
print("peak", abs(x).max())
print("return intervals", s["host_return_interval_ms"])
PY
```

A complete file can still contain late blocks. Compare host return intervals with guest completion timestamps. The time spent using backup audio, the time the main worker took to restart, and the longest interval between outputs answer different questions.

## 6. Try to disprove the design

On the dedicated test guest, `make load` replays a fixed recording with increasing synthetic CPU contention. Its final control lowers the output thread from FIFO 62 to FIFO 10, then restores it. Review [the results](evidence/full/load.json) and check for longer return intervals, more RAW blocks, and missed deadlines. A VM host can deschedule the entire guest. Report observed stalls separately from an explanation of their cause.

Run `make gate` to audit the saved plan evidence. It deliberately returns failure while any original target is missed or unmeasured. See [the measurement guide](evidence/full/README.md) for the scope of each sample. Passing an audio continuity exercise would establish neither clinical benefit nor dependable alarm audibility.

## Credits

This lab uses UW Aurchestra, the QNX 8.0 SDP and ONNX Runtime, QEMU through qnx-hvf, Clarity, LibriSpeech and the [listed audio sources](../CREDITS.md). It was developed with AI coding assistance. The linked C files and runnable exercises are part of Earshot.
