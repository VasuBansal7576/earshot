# How quickly does listening resume?

A deadline inside the guest and a wait at the ear are different outcomes. The listening room receives stereo packets over a network connection. Web Audio consumes them on its own clock. The listener can run out of audio even when every QNX source block eventually arrives. The guest's original output, the WAV download and the history used to score the safety goals are unchanged by this experiment.

## Fixed comparison

Use the [actual worklet](../site/listen/pcm-worklet.js) in a [Node simulation](../tests/playout.cjs). Start a 128-frame callback at the first recorded return and every 8 ms thereafter at 16 kHz. Queue every arrived 96-frame stereo packet before that callback. Stop at the callback accepting the final packet. The test does not drain the remaining queue. Record stops, total empty frames, queue occupancy after callbacks, discarded frames and playback start. Missing frames count even when the wait lasts several callbacks. The same transport trace drives each policy. A repeated test signal replaces the waveform. The rate controller only examines sample counts and the callback clock.

* **Fixed** waits for five packets, then plays queued samples at their original rate. After starvation it waits for five again. This is the live page with smoothing off.
* **Earlier** preserves the previous feedback rule solely as a control. It raises the target by one packet on a stop, up to ten packets. It returns one every 30 seconds without a stop. Its low-pass weight is 0.008 and its set point is the target plus 32 frames.
* **Current** starts after five packets too. A queue below 432 frames at callback entry earns one additional packet of reserve, at most once every four seconds. A stop earns another. The target never exceeds eight packets. A stable 30 seconds gives one packet back. The feedback weight is 0.03 with a set point 64 frames above target, halfway through a callback. Both adaptive policies use the same gain and cap the speed correction at ±0.25%.

The new rule changes how quickly we respond to a shortage. It does not hold the audio until the new target is full while playback is already running. Actual queue length can exceed the target. On a partial callback at starvation, up to 16 available samples taper to zero. The first 16 samples after restart taper in. The two channels use the same read position and gain. There is no generated speech, copied phrase or replacement for missing material.

## Development and independent check

The development data are the complete [mixed-workload recording](evidence/field/soak/endurance.json). We tried shorter restarts, several low-water marks, target caps and feedback weights on these timings. In a fast queue simulation, restarting after three packets reduced time waiting but increased interruptions from 34 to 71. We chose early feedback with the same initial reserve instead. Both fewer stops and less waiting matter. Extra queue delay is a cost.

Before recording the independent million-block run, freeze the controller and these comparisons. Use the stock QEMU binary, 1,000 µs WFI spin limit and the dedicated guest's 1 ms TCP acknowledgement setting. Avoid concurrent project builds and browser checks. Score both recordings separately. The main outcome is total time waiting after playback starts. Also compare the stop count and median and p95 queue delay to the earlier adaptive policy. Look for no more than 6 ms additional median or p95 delay. A run with no stops has no room for a reduction. Report any regression. Do not reclassify a late QNX output or a missed source as a success because the browser had a reserve.

This is a replay on a fixed callback clock. It excludes the actual browser event loop, physical device clock, loudspeaker, microphone and Bluetooth. Neither a lower stall count nor a higher model score establishes a human listening benefit.

## Reproduction

The compact capture begins with ASCII `ERT1`, a uint32 packet count and a uint64 first send timestamp. Two uint32 vectors follow, send-time differences starting with zero and per-packet round-trip times. All numbers are little-endian and all times are nanoseconds on the Mac clock. [The reader](../tests/return_clock.cjs) reconstructs the full bridge CSV and verifies the original SHA-256. Received and sent times are never subtracted from guest timestamps.

```sh
node tests/playout.cjs
node tests/playout.cjs --archive docs/evidence/field/soak/returns.ns.gz --check
node tests/playout.cjs --archive docs/evidence/field/quiet/returns.ns.gz --check
```

The first command also checks clock offsets through ±1,800 ppm, channel alignment, level, callback starvation, queue overflow, wraparound, packet rejection, microphone framing and erasure on close.
