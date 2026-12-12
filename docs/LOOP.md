# Measure the sound at the phone

[Open the phone test](../site/loop.html). The numbers that appear after **Try it with test signals** are generated entirely in memory. They check the analysis. They are not measurements from a Mac or earbuds.

The application can time the journey from an acoustic marker in the room to the sound returning to the same phone. Using one recorder keeps both timestamps on one clock. The phone and Mac do not need to exchange clock readings, connect to each other or share a network. The Mac needs its own QNX guest.

## Equipment and setup

1. On your phone, open the [test](../site/loop.html) over HTTPS. Browsers require a [secure context and permission for microphone input](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia). If the browser cannot capture at 16 kHz, use **Choose file** with an external recording instead. The downloadable coded WAV contains both sweeps.
2. On the Mac, stop any audio session and start [Live.command](../Live.command). Choose **Flat**, **No fitting** and switch off **Mix individual sounds**. Open **Measure speaker and earbud delay** and select **Mac marker return**. This route is available on the loopback app. The normal live microphone still requires headphones.
3. Leave the Mac input set to the built-in microphone, including after connecting a Bluetooth output. Keep output low, take earbuds out of your ears and ask everyone nearby before recording. Stop immediately if you hear feedback. Keep the phone still, near the Mac microphone. Place the output being measured close enough for the phone to hear its return.
4. With the Mac return **off**, record **Silent Mac** on the phone. This captures the reference sound and checks whether the room itself already produces a detectable second copy.
5. Select the Mac speakers in the operating system. Start the Mac marker return. Wait for **Ready for phone**, then record **Mac speakers** on the phone. Require all six windows on the Mac and check for interruptions. Keep both pages in front.
6. Change only the output to the earbuds. Recheck the microphone, restart the Mac return and record **Earbuds**. Repeat the control if you change the room, phone or positions. **Save numbers** downloads a report without samples, filenames or device identifiers. Each new control clears both routes. **Clear** discards all readings in this tab.

Phone audio stays in memory on the phone. The Mac detects the cue locally. Short microphone windows may contain other sounds occurring at the same moment. Those samples go to the local Mac service and its QNX guest, in the same transport format as live listening. Earshot does not offer microphone replay or save an audio file in this test. The usual guest timing logs still apply. Stop, interruption, tab changes, a six-window limit and a timeout all release the devices. Do not connect this mode to the ordinary open microphone.

## Signal path

Each pair has a falling cue followed by a rising measurement sweep. Each sweep lasts 18 ms and covers 550 to 3,900 Hz. Their starts are separated by 128 ms. Pair starts are two seconds apart. The [Mac worklet](../site/listen/loop-worklet.js) matches the cue on the first channel. A match schedules one 24 ms window starting three milliseconds before the expected rising sweep. At most six windows can open and the detector waits 1.5 seconds before accepting another cue. Outside these windows the input is zero. The gate normalizes from the cue energy with a maximum multiplier of ten. Input and returned digital peaks are capped at 0.045 before monitor volume. A digital cap cannot determine physical loudness.

The worklet sends the microphone samples at their original times. No synthetic replacement or delayed playback of a captured chunk is used. The [usual live transport](../bridge/live.py) checks packet order and peak level and keeps four microphone blocks in flight. The [ordinary adaptive monitor](../site/listen/pcm-worklet.js) plays the guest return. No file reserve is used. A queue underflow or overflow invalidates that run. Repeated zeros outside the marker windows are intentional. This experiment does not enter the continuous-sound score.

The [phone analyzer](../site/listen/loop-core.js) looks only for the rising sweep. It checks the cadence, normalized correlation and relative peak level. It rejects a second sound in the control, more than two matches in a pair, fewer than four usable pairs, out-of-range intervals, excessive variation and clipped or invalid recordings. It reports the median of the direct-to-return gaps in each route and their difference. The measurement includes propagation, microphone and OS buffers, browser scheduling, QNX, playback and the output hardware. A route change can affect several of those at once. Stable echoes, room noise and device processing can still fool the estimator. The time between the two different sweeps is never subtracted from an acoustic result.

## Reproduce without opening a device

```sh
node tests/loop_core.cjs
world/.venv/bin/python tests/browser.py --only loop
# With a prepared, idle development guest
world/.venv/bin/python tests/browser.py --guest --only loop_guest
```

The [gate tests](../tests/loop_core.cjs) exercise sample positions, inverted stereo, clipping, dropped sounds, a missing return, echoes, cooldown and a fixed bound on capture. The [phone checks](../tests/loop.cjs) use muted Chromium and deterministic synthetic streams in place of permissioned input. The [Mac checks](../tests/loop_guest.cjs) send synthetic microphone markers through the real QNX guest, compare the returned samples and inspect the number of open windows. They never measure an acoustic path. The [Python analyzer](../bridge/loop_delay.py) is an independent option for earlier recordings without the control. It uses a less strict three-pair threshold.
