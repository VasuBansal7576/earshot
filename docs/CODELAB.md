# Keep audio moving when a neural network stops on QNX 8.0

If the speech model dies during the word “sail”, which process produces the next syllable?

You’ll inspect a real QNX kernel trace, find the exact samples that crossed a process restart, and test whether audio delivery stayed on time. If you have a QNX 8 development guest, you’ll repeat the failure yourself.

| Path | Time | What you need |
| --- | --- | --- |
| Replay | About 10 minutes | Earshot source checkout and Python 3.9 or newer. No packages, account, VM or sound device required. |
| Live experiment | About 10 minutes after setup | Apple Silicon Mac, licensed QNX SDP 8.0, qcc, QEMU/HVF, prepared Docker image and the [build instructions](../BUILD.md). |

Use a terminal in the repository root. All commands in this lesson run with playback off. To listen, use the [restart player](../site/index.html#fault) via [Listen.command](../Listen.command) or the hosted listening room. Start at a low volume.

## 1. Find the process that owns the deadline

Each microphone has a sample rate of 16,000 Hz. The processing block is 96 stereo frames. Divide 96 by 16,000 to get **6 ms**. A speech estimate arriving after the deadline belongs to an earlier moment. Playing it on the next tick could displace a consonant.

Read the short path through these files, in order.

1. In [io.c](../qnx/src/io.c), find `timer_create`. A periodic timer on `CLOCK_MONOTONIC` delivers QNX pulses. The FIFO 61 input thread releases work for the next block and wakes the FIFO 62 output thread for the prior block. The timer requests [high-resolution wakeups](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/timing_tolerance.html). The request cannot guarantee when the host schedules a virtual CPU.
2. In [ai.c](../qnx/src/ai.c), find `warmup`. The two independent workers publish estimates in their own rings. On a restart, the first four steps rebuild recurrent state before estimates can be used. [workers.plms](../qnx/workers.plms) instructs the QNX Process Launch and Monitor Service to restart the failed process.
3. In [out.c](../qnx/src/out.c), find `candidate_ok`, `big_status` and `small_status`. The output thread reads the already available slots. It checks the original block identity, completion stamp and finite values. In ordinary speech mode the choice is equivalent to the following pseudocode.

```text
deadline = arrival + 6 ms
if current BIG estimate is valid and ready by deadline
    use BIG
else if current SMALL estimate is valid and ready by deadline
    use SMALL
else
    use aligned room audio
```

The [mixer](../core/pipeline.c) runs downstream. Its warning input comes from the stereo room, independently of either model. Its final limiter belongs to the output process. The model processes cannot open the output mapping for writing. [See the actual denial codes](../qnx/SECURE_STATUS.md).

**Predict before checking**

When QNX reports the main thread dead, must the very next finished block be SMALL? Write down your answer. If the listening room is open, [try three questions on the source log](../site/trace.html?take=word#quiz). Each answer moves the cursor to the corresponding block or explains how to check the whole recording. You can [repeat the exercise during a pause](../site/trace.html?take=pause#quiz).

## 2. Follow the last BIG block

```sh
python3 qnx/lesson.py
```

[The checker](../qnx/lesson.py) reads the original [float WAV](../site/listen/crash/word-out.wav), [1,400-row mixer log](evidence/field/word-blocks.csv), [dispatch map](../site/listen/word-dispatch.json) and [kernel events](evidence/field/word_kernel.json). It verifies the hashes of the audio, checks every block’s absolute peak against the trace and matches the process identifiers to the recording. The kernel event is `THDEAD` for the original BIG worker’s main thread. In the converted trace the request is at 1,000,000 microseconds.

| Source block | Finish relative to request | Signal |
| ---: | ---: | --- |
| 663 | +4.187 ms | BIG |
| 664 | +10.042 ms | SMALL |
| 687 | +148.202 ms | SMALL |
| 688 | +154.082 ms | BIG |

The old worker’s thread died about **54 µs** after the request. Block 663 still used BIG because the estimate was already available. A completed estimate survives in shared memory. The output thread never has to join the worker or wait for the replacement.

Start of fallback in the returned WAV is frame `664 × 96 = 63,744`. The end is frame `688 × 96 = 66,048`, exclusive. The difference is 2,304 frames or **144 ms of audio**. The restart interval on the guest clock and the duration of backup audio answer different questions.

## 3. Check the arithmetic yourself

This short exercise uses only the CSV so you can compare your own result with the checker.

```sh
python3 - <<'PY'
import csv
from pathlib import Path

with Path("docs/evidence/field/word-blocks.csv").open() as f:
    rows = list(csv.DictReader(f))
assert [int(row["sequence"]) for row in rows] == list(range(1400))
backup = rows[664:688]
assert {row["lane"] for row in backup} == {"SMALL"}
assert rows[663]["lane"] == rows[688]["lane"] == "BIG"
gaps = [(int(b["finish_ns"]) - int(a["finish_ns"])) / 1e6
        for a, b in zip(rows, rows[1:])]
print(len(backup) * 6, "ms covered by the backup")
print(sum(g > 12 for g in gaps), "source intervals over 12 ms")
print(round(max(gaps), 3), "ms longest source interval")
PY
```

You should get 144, 3 and 16.308. The three intervals are from the whole 8.4-second recording. The CSV represents completed source blocks. A QNX tick holding the previous input while waiting for the host does not advance the source sequence. The [million-block timing test](evidence/field/RESULTS.md) checks consecutive output ticks, including holds. Neither measurement is a physical microphone-to-earbud delay.

## 4. Challenge the explanation

```sh
python3 qnx/lesson.py --take pause
python3 tests/lesson_evidence.py
```

In the second recording the request fell in a pause. SMALL covered blocks 428 through 449. All 1,400 returns are present, no block is entirely zero, and the longest source interval was 11.992 ms. Compare with the first run. Does zero silent audio prove that every deadline was met?

The negative controls make ten changes in memory, including a duplicated sequence number, a wrong lane, damaged WAV data and a missing thread-death event. The checker should reject all ten. These tests never change the source files.

## 5. Repeat on your QNX guest

Complete [host setup](../BUILD.md) first. Use the dedicated development VM and leave other streams stopped. This part selects the café preset, disables the 20-channel mixer, chooses the normal profile and intentionally terminates **one Earshot BIG worker**. It leaves QPLMS responsible for recovery.

```sh
make setup
curl -fsS http://127.0.0.1:7001/stats
make trace
```

Check the stats for `onnxruntime`, both ready worker PIDs and an idle stream. The [capture script](../qnx/kill_trace.py) feeds 8.4 seconds of a generated room, starts `tracelogger`, and writes `kill_ai` to the QNX resource manager at `/dev/earshot/chaos`. It confirms a different, ready PID and retrieves the kernel and application records. [traceprinter and the converter](../qnx/kernel_trace.sh) align hardware cycles with the application clock using bracketed [ClockCycles samples](../qnx/src/clock.c).

The command prints a new directory under `bridge/out/lesson-*`. Keep it for review. Its `kernel.json` is a Chrome trace file. Import it into a compatible trace viewer to examine the four virtual CPUs and the output markers. Its `dispatch.json` gives the same events around the request. The returned audio is `out.wav`. To recheck the latest lesson without touching the guest, run

```sh
python3 qnx/lesson.py --capture "$(python3 -c '
from pathlib import Path
print(max(Path("bridge/out").glob("lesson-*"), key=lambda p: p.stat().st_mtime))
')"
```

Expect different PIDs, trigger position and timings. Compare contiguous source blocks, changes in lane, absolute peak and the longest interval. Retain a late run. If the trace lacks a death event, inspect `sync.json`, `scheduler.txt` and the capture log before interpreting the output. If the original process is still present, check which guest is listening. Leave the outcome open until all three records agree.

## Where to go next

Try the [priority experiment](../site/priority.html) and [virtual sound device](../site/device.html). The first isolates the cost of demoting output under load. The second separates model selection from the problem of keeping a device supplied. For the project’s next timing problem, inspect the [host scheduler experiment](../infra/hvf/README.md).

Earshot is a research prototype on QNX 8.0 AArch64 in QEMU. The speech estimates use the University of Washington’s Aurchestra research. [Credits](../CREDITS.md) · [Audio sources](../ASSETS.md) · [Known limitations](../LIMITS.md)
