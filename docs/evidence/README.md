# From a sound sample to a claim

Use the [current results](field/RESULTS.md) for the 18 original checks. Each result has its own inputs and test conditions. The [release audit](../../tests/audit.py) recomputes decisions and checks the listening assets with the guest switched off. A web player can replay guest measurements, make a new local computation or send a permitted stream to QNX. Those operations answer different questions.

| To check | Start with | Then inspect |
| --- | --- | --- |
| Did the results reproduce? | [Independent rebuild](recheck/README.md) | [Four missed tests](recheck/summary.json), [measurements](recheck/measures.zip), [check the scorecard](../../tests/recheck.py) |
| Could a warning stay muted? | [288 field recordings and effects](../../world/recordings/README.md) | [864 trials](field/recordings.csv), [block results](field/recordings.bin.gz), [ambulance](../../site/recordings.html?clip=378257) |
| Can book readings trigger the detector? | [Two sets of 40 readers](../../world/recordings/readers/RESULTS.md) | [Results and playable selections](field/readers/summary.json), [all parts](field/readers/parts.csv) and [every decision](field/readers/decisions.gz) |
| Did the extra model help? | [Five conditions](../../world/recordings/second/PROTOCOL.md) | [331 new clips](../../world/recordings/second/README.md) and [all raw scores](field/second/windows.zip) |
| What changed when I tapped? | [Eleven actions](../../site/taps.html) | [Full capture](../../site/listen/controller/capture.json) and [replay verifier](../../web/controller.py) |
| Did a recognizer find the answer? | [128 QNX decodes](../../captions/RESULTS.md) | [Compare guesses and recordings](../../site/lookup.html), [tokens](field/words/tokens.jsonl.gz) and [answers](field/words/lookup.json) |
| Which words changed? | [Questions and transcripts](field/phrases.json) | [Raw scores](field/scores.csv), [guest records](field/profile_captures.json), [loudness and MP3 digests](field/listening.json) |
| What was in the room? | [All 206 scenes](field/scenes.csv) | [Compressed recipes](field/scenes.jsonl.gz), [source notes](../../ASSETS.md) |
| Does a saved mixer retain the whole recording? | [Studio and privacy notes](../STUDIO.md) | [Browser round trip](../../tests/remix.cjs) and [file checks](../../tests/mix_snapshot.cjs) |
| Would reordering the speech weights be faster? | [Test conditions](../../web/voice_speed/PROTOCOL.md) | [48 worker runs](field/voice_speed.json) and the [decision](../../web/README.md#picking-the-browser-implementation) |
| Can the browser run all 20 sound classes? | [Comparison plan](../../web/stems/PROTOCOL.md) | [Recurrent state controls](../../web/stems/render.cjs), [57.6 million samples](field/browser_studio.json), [audit](../../web/stems/study.py) and [browser checks](../../tests/personal.cjs) |
| Could I find one voice at a table? | [Three speakers and three angles](../../direction/TABLE_RESULTS.md) | [54 QNX views](field/table/summary.json), [recording log](field/table/receipts.json) and [playback data](../../site/listen/table/catalog.json) |
| Which source did the new build use? | [Paired playback trials](field/windows/README.md) | [Capture windows](field/windows/summary.json), [19 timing records](field/windows/clocks.json.gz) and [input checks](../../world/source_manifest.json) |
| Did pointing forward help? | [Directional protocol](../../direction/PROTOCOL.md) | [180 mixtures](field/direction_trials.jsonl), [paired listening scores](field/direction_scores.csv) |
| What changed without the siren? | [57 paired rooms](../../direction/WITHOUT_SIREN_RESULTS.md) | [Timing and results](field/without-siren/summary.json), [score pairs](field/without-siren/paired.csv) and [replay](../../site/passing.html) |
| Which other sounds opened the warning path? | [Remove one source at a time](../../site/passing.html#opening) | [Reconstruction rules](../../direction/OPENINGS.md), [all combinations](../../site/listen/openings.json) and [original guest logs](field/without-siren/openings.zip) |
| Did resuming the model help after a restart? | [Two paired tests](../../recovery/RESULTS.md) | [Hear the returns](../../site/return.html), [all measurements](field/recovery/summary.json) and [the recording reader](../../recovery/player.py) |
| Could I restart it during my own sentence? | [Kitchen study](../../web/kitchen/RESULTS.md) and [plan](../../web/kitchen/PROTOCOL.md) | [Twelve playable examples](../../site/kitchen.html), [all results](field/kitchen/summary.json) and [24 additional runs](field/kitchen/comparison.zip) · [After the first main block](field/kitchen/after.csv) |
| Did both filters help? | [170 rooms and six listening tracks](../../site/front.html#conversation) | [Matched takes and decision traces](../../direction/CONVERSATION_RESULTS.md) |
| How can I test a word on first listen? | [Four forms](../LISTENING_SESSION.md) | [96 matched recordings](field/session.json) and [scoring rules](../../web/session/app.js) |
| Did the intended speaker stay selected? | [Turn protocol](../../direction/TURNS.md) | [All 320 endings](field/turn_trials.jsonl), [guest audio records](field/turn_qnx.json), [interpretation](../../direction/FINDINGS.md) |
| Can I choose when to stop it? | [Eight recordings](../WORD_RESULTS.md) | [Per-word outcomes](field/word-choice.json), [acquisition and verification](../../web/word/card.py) |
| What happened when the process died? | [Executable lesson](../CODELAB.md) | [Each source block](field/word-blocks.csv), [kernel timeline](field/word_kernel.json), [unmodified output](../../site/listen/crash/word-out.wav) |
| What did the phone recognize? | [Meter protocol](field/METER_PROTOCOL.md) | [Baseline](field/meters.json), [held-out ranking results](field/shortcuts.json) |
| Which sliders changed the intended sound? | [Fader and preset protocol](../FADERS.md) | [20 classes](field/faders.json), [100 paired mixtures](field/faders.jsonl), [all six presets in two rooms](field/presets.json) |
| How fast is the live graph? | [Replay and interpretation](field/STREAM.md) | [Timing](field/timing.json), [nanosecond records](field/stream.ns.gz), [partial recording](field/loaded/README.md) |
| Can one core do the same work? | [Arm implementation](../../models/c_infer/accelerate/RESULTS.md) | [Four boots](field/native/summary.json), [isolated steps and parity](field/native/steps.json), [interactive comparison](../../site/compute.html) |
| Where did timing fail? | [Load tests](field/load.json) | [Dedicated run](field/quiet/endurance.json) and [late intervals](field/quiet/late.json), [mixed-use run](field/soak/endurance.json) and [late intervals](field/soak/late.json) |
| Where was the virtual audio CPU? | [Guest and host clock brackets](../../infra/ticks/README.md) | [Four paired boots](field/virtual-clock/README.md), [five overlaps](field/virtual-clock/summary.json) and the [retained spans](field/virtual-clock/regions.json.gz) |
| What could the monitor play on time? | [Recorded clocks](../PLAYBACK.md) and [four queue sizes](../BUFFERS.md) | [Dedicated run](field/quiet/playout.json), [mixed-use run](field/soak/playout.json), [paired browser comparisons](field/monitor.json) |
| Which sessions drove the virtual sound card? | [QNX driver](../../qnx/audio/README.md) | [Period and PCM checks](field/sound.json) |

The paired hearing score is computed using the original signal and the listener profile inside HASPI. The loss simulation you can hear is a separate illustration. A higher score is a model prediction. No human speech-understanding test has been performed here.

## Earlier builds

The [previous full run](full/README.md), [intermediate runs](revision/README.md) and notes below preserve earlier inputs, recordings and methods. Their timing and scores belong to those revisions. The lab and archived café example still let you hear some of the recordings.

### Original kitchen question

The first sentence of Kitchen 14 is LibriSpeech test-clean utterance `2094-142345-0053`. The target says “For if he's anywhere on the farm, we can send for him in a minute.” The first sentence of Kitchen 08 is from `5142-33396-0022`, and Kitchen 26 starts with `8455-210777-0007`. Each scene continues after the quoted words. The earlier film trims Kitchen 14 to the first 3.9 seconds. It uses the same playback gain for both versions.

[Scores](scores.csv) and [summary](summary.json) preserve the original results. Rows marked eval are 30 six-second scenes, each with original, fitted and AI conditions. The 18 demo rows come from six different, longer examples with three profiles. Their [empathy manifest](empathy.json) describes the separate [audio lab](../../site/lab.html). The lab's adjustable office, applause and street stems are offline Mac references.

[The builder](../../hearing/build_listening_room.py) reads the scored captures, checks matching inputs and trims 174 samples of delay from both processed versions. The original ends 174 samples early so all tracks span the same 95,826 samples at 16 kHz. A constant gain per track matches integrated loudness for listening. Actual post-encode levels are in [data.js](../../site/listen/data.js). Opening playback applies Clarity MSBG offline to both sides. MSBG is illustrative. The scores use the unmodified captures with the hearing profile inside HASPI. The site uses file suffix 0 for the original, 1 for Earshot and 2 for fitted RAW. An s after the scene number selects the illustration.

[Kitchen input](../../site/listen/kitchen.wav) is the original float stereo WAV. [Kitchen run](kitchen-run.json) records an independent live playback through the local guest with the café preset and moderate fitting. Only top-level sent, received, seq_errors and silent_blocks describe the six-second interval. Nested guest counters accumulate across runs. This smoke check does not replace the scored captures.

### Original café restart

The third forced stop in [terminal_kills](../../video/footage/MANIFEST.md#terminal_kills) is the one shown. [handoff.csv](handoff.csv) ties each returned block to its guest trace ID, selected model, override state and pre-encode peak across both channels. The excerpt contains sequences 4250 through 5249, starting at 25.500 s of the capture. The main process gives way to the smaller model from 4735 through 4749 inclusive. That is 2.910 to 3.000 s into this replay. The independent alarm override is off in this window. The terminal is synchronized to about 30 ms. Use the trace for individual blocks. The audio clip is normalized for playback. This is a measured handoff interval, distinct from process restart time.

The [60-second run](../../qnx/evidence/acceptance-summary.json) with 20 forced stops is a separate test before detector retuning. An all-zero counter cannot establish freedom from audible clicks, distortion or transport delay. The [runtime report](../../qnx/REPORT.md) includes a failed all-core stress test.

### Original replication scope

The listening files, aligned handoff rows and scores are published. Raw capture directories and licensed guest images are local build outputs. Rebuilding the listening files from scratch needs the matching guest captures, the filmed café master and the hearing environment. See [build instructions](../../BUILD.md) for running a new clip and [credits](../../CREDITS.md) for attributions.
