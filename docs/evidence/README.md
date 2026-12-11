# From the recording to the result

The [listening room](https://vasubansal7576.github.io/earshot/site/) runs without an account. The static site plays captures. The optional [local bridge](../../bridge/listening_room.py) processes a new clip inside an already running QNX guest.

## The kitchen question

The first sentence of Kitchen 14 is LibriSpeech test-clean utterance `2094-142345-0053`. The target says “For if he's anywhere on the farm, we can send for him in a minute.” The first sentence of Kitchen 08 is from `5142-33396-0022`, and Kitchen 26 starts with `8455-210777-0007`. Each scene continues after the quoted words. The film trims Kitchen 14 to the first 3.9 seconds. It uses the same playback gain for both versions.

[Scores](scores.csv) and [summary](summary.json) preserve the original results. Rows marked eval are 30 six-second scenes, each with original, fitted and AI conditions. The 18 demo rows come from six different, longer examples with three profiles. Their [empathy manifest](empathy.json) describes the separate [audio lab](../../site/lab.html). The lab's adjustable office, applause and street stems are offline Mac references.

[The builder](../../hearing/build_listening_room.py) reads the scored captures, checks matching inputs and trims 174 samples of delay from both processed versions. The original ends 174 samples early so all tracks span the same 95,826 samples at 16 kHz. A constant gain per track matches integrated loudness for listening. Actual post-encode levels are in [data.js](../../site/listen/data.js). Opening playback applies Clarity MSBG offline to both sides. MSBG is illustrative. The scores use the unmodified captures with the hearing profile inside HASPI. The site uses file suffix 0 for the original, 1 for Earshot and 2 for fitted RAW. An s after the scene number selects the illustration.

[Kitchen input](../../site/listen/kitchen.wav) is the original float stereo WAV. [Kitchen run](kitchen-run.json) records an independent live playback through the local guest with the café preset and moderate fitting. Only top-level sent, received, seq_errors and silent_blocks describe the six-second interval. Nested guest counters accumulate across runs. This smoke check does not replace the scored captures.

## The café restart

The third forced stop in [terminal_kills](../../video/footage/MANIFEST.md#terminal_kills) is the one shown. [handoff.csv](handoff.csv) ties each returned block to its guest trace ID, selected model, override state and pre-encode peak across both channels. The excerpt contains sequences 4250 through 5249, starting at 25.500 s of the capture. The main process gives way to the smaller model from 4735 through 4749 inclusive. That is 2.910 to 3.000 s into this replay. The independent alarm override is off in this window. The terminal is synchronized to about 30 ms. Use the trace for individual blocks. The audio clip is normalized for playback. This is a measured handoff interval, distinct from process restart time.

The [60-second run](../../qnx/evidence/acceptance-summary.json) with 20 forced stops is a separate test before detector retuning. An all-zero counter cannot establish freedom from audible clicks, distortion or transport delay. The [runtime report](../../qnx/REPORT.md) includes a failed all-core stress test.

## Replication scope

The listening files, aligned handoff rows and scores are published. Raw capture directories and licensed guest images are local build outputs. Rebuilding the listening files from scratch needs the matching guest captures, the filmed café master and the hearing environment. See [build instructions](../../BUILD.md) for running a new clip and [credits](../../CREDITS.md) for attributions.
