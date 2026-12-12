# What did QNX play during my restart?

[Standard guest](../site/listen/takes/onnxruntime.html) · [Arm guest](../site/listen/takes/neon-speech.html) · [Log summaries](evidence/field/takes.json)

Start quietly. Select **Signal** and listen at quarter speed. Each vertical position answers a different question. Did the main model produce a usable estimate? If it didn’t, did the backup cover that block? Did the mixer need to fall back to the room? Did the independent monitor override that choice?

These are recordings of a working controller and two QNX guests. The audio comes from a simulated café. The pictures are drawn from the guest output log. The mark for each command is the first output finish at or after the signal. An estimate can still be ready when the worker stops. A nearby change of route can have other causes.

## Make a new one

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
world/.venv/bin/python tests/browser.py --only inspect_fixture
world/.venv/bin/python tests/browser.py --guest --only inspect
make arm-test
node tests/saved_takes.cjs --check
```

The first two commands use constructed examples. The next two stop and restart a real QNX worker while Chrome is muted. The standard guest test checks the downloaded input and output against every binary packet received by the tab. Both tests reopen the saved file with the server out of the playback path and compare the exported CSV with the original. The test scripts use the [same scene recipe](evidence/field/scenes.csv). They run different control sequences, so these examples cannot compare speed or quality. Use the [four-boot trial](../models/c_infer/accelerate/RESULTS.md) for that question.
