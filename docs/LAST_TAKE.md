# What did QNX play during my restart?

[Standard guest](../site/listen/takes/onnxruntime.html) · [Arm guest](../site/listen/takes/neon-speech.html) · [Log summaries](evidence/field/takes.json)

Start quietly. Select **Signal** and listen at quarter speed. Each vertical position answers a different question. Did the main model produce a usable estimate? If it didn’t, did the backup cover that block? Did the mixer need to fall back to the room? Did the independent monitor override that choice?

These are recordings of a working controller and two QNX guests. The audio comes from a simulated café. The pictures are drawn from the guest output log. The mark for each command is the first output finish at or after the signal. An estimate can still be ready when the worker stops. A nearby change of route can have other causes.

## Try a restart on one word

On a [provisioned Mac](../BUILD.md), open [Live.command](../Live.command) and choose **A friend in a café** with **Face forward** off. Expand **Choose a word for the restart**, pick a word and press **Start and restart**. Only this button schedules a real restart. Opening the page, selecting a word or using the ordinary **Start listening** button leaves the worker alone.

Keep the tab visible and the phone controls idle. Stop before the target to cancel. After the request goes out, stopping playback cannot take it back. In about nine seconds, listen from the chosen word and check the red mark against the shaded syllables. The marker can land outside the selected word. The replay starts up to 288 ms before the word when you press **Listen from**. The rest of the controls below work on the same take.

This uses a [fixed, transcribed recording](../site/listen/crash/index.json). It never listens for your voice. The controller verifies the first 197 packets before it requests a restart, then checks the rest of the 8.4-second sentence against the original stereo samples. A changed source, conflicting command, missing log or unconfirmed replacement prevents a word match. The controller estimates the position from the two output ticks around the signal. Held ticks leave the input position unchanged. The word boundaries are approximate.

The local summary distinguishes the worker change from the mixer selecting the main model again. It counts unique fallback packets until that first return and checks the 12 ms limit on all surrounding ticks, including holds. A completed main estimate can still be ready at the signal. The downloaded replay includes the guest signal and audio, starting 1.182 seconds into the source. Word choice and process IDs stay in the current tab. Use the [separate kernel experiment](WORDS.md) for thread-death timing.

## Record a passage manually

1. Start [Live.command](../Live.command) on a [provisioned Mac](../BUILD.md). To try the separate Arm build, use [Arm.command](../Arm.command). Choose **A friend in a café** or another of the six built-in 30-second scenes. Leave Face forward off.
2. Start listening. Set the mix, then use **Restart main AI** or **Pause for 2 s**. Watch for confirmation. Record a second or two after the action. No command is required just to inspect a passage.
3. Use **Stop and inspect this take**. The sound stops. The bridge reads the end of the output log through the pinned guest connection. This operation is unavailable for the microphone, personal files, AMI recordings, reader selection and directional recordings.
4. The replay keeps at most 1,333 complete pairs of input and output blocks, or 7.998 seconds. Choose **Next change**, **Signal**, **Backup** or **Longest interval**. The arrow keys move the focused time slider by one block. Replay compares two recordings at the same packet position. They have different levels and can differ in processing delay.
5. **Save a standalone replay** writes one HTML file with the two recordings, block times, source choices, event position, player and credits. Open it offline in a recent browser. Under **Read the log**, download the tick table as CSV. Erasing the take or starting another session clears the in-tab copy. Previously downloaded files remain on disk.

## What gets checked

The [server](../bridge/phrase_trace.py) accepts the end position only on the active stream. It closes the PCM connection before requesting a fixed, bounded log tail. It checks the session and output counters, trace continuity, clock order, sequence numbers and the exact 32-bit output peak of every retained packet. A held tick can explain a longer delay but adds no second packet. The [player](../site/listen/take.js) verifies the peaks again, using the samples in the browser. If either copy disagrees, the app refuses to present the trace.

The player highlights the selected route before the stereo override. A transition can crossfade two sources. The timing table includes held ticks and uses nanoseconds from the first included output finish. The audio omits the waiting between packets. A delay between guest outputs does not measure a browser interruption, device delay, Bluetooth delay or audibility. See the [playback tests](RESERVE.md) for that distinction.

A saved replay includes checksums for accidental corruption. A checksum cannot establish authorship. Treat an unfamiliar HTML file like any other program. From a trusted checkout, inspect a file without running its embedded script with `node tests/saved_takes.cjs --verify /path/to/Earshot-replay.html`. This checks the data and compares the entire document with the current exporter. A different player revision can also fail that comparison.

## Reproduce the checks

```sh
world/.venv/bin/python tests/phrase_trace.py
node tests/restart.cjs
world/.venv/bin/python tests/browser.py --only inspect_fixture target_fixture
world/.venv/bin/python tests/browser.py --guest --only inspect target
make arm-test
node tests/saved_takes.cjs --check
```

The first three commands check the original sentence and constructed decision logs. The next two stop and restart a real QNX worker while Chrome is muted. The standard guest checks compare saved samples with the packets received by the tab. The word test records all eight offsets, including any misses, in the test folder. The manual and Arm tests also reopen the saved file with the server out of the playback path and compare the exported CSV with the original. The test scripts use the [same scene recipe](evidence/field/scenes.csv). They run different control sequences, so these examples cannot compare speed or quality. Use the [four-boot trial](../models/c_infer/accelerate/RESULTS.md) for that question.

## What happened in the browser?

In one [recorded Chrome run](evidence/field/live-browser.json), the stop signal landed inside all eight estimated word boundaries. The signals came 4.1 to 7.2 ms before the intended word midpoints. Each request caused a single verified QNX replacement. None of the eight saved excerpts had held ticks. A different run can miss. The display interpolates the signal time between guest ticks. It cannot tell which exact audio sample was playing when the process died.

The [live check](../tests/target.cjs) compared each exported channel with its original packets. The [offline check](../tests/live_reports.cjs) recomputes word membership and offsets from the summaries. These are separate from the [eight pre-recorded word examples](WORD_RESULTS.md) and the earlier recording used in the film.
