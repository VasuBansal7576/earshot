# What happened to each Earshot feature?

The [original proposal](earshot-plan-v3.html) is a design brief. These 56 rows point to what runs today, what changed during testing and which claims still require equipment or people. The [18 scored checks](evidence/field/RESULTS.md) have separate criteria. A working control does not imply that its target passed.

## A · Speech and mixing

| ID | What you can check |
| --- | --- |
| A1 | [Four QNX model comparisons](evidence/field/parity.json) cover the UW speech and multichannel models. The worst audio error was 0.00000158. [Internal state can drift](../models/REPORT.md) beyond the audio tolerance. |
| A2 | [Mix 20 estimates](../site/studio.html) from QNX. The [live mixer](evidence/field/mixer.json) combines speech, the stereo remainder and any matching class estimates that are ready. The range is −60 dB (mute) to +12 dB. [Each fader’s measured effect](../site/results.html#faders) includes leakage and fallback. |
| A3 | [Phone tests](evidence/field/SHORTCUT_PROTOCOL.md) compare labels against known stems. The learned ranking shows fewer wrong labels and also misses some correct ones. [Every choice](evidence/field/shortcuts.json) includes the baseline. |
| A4 | [Apply CPU pressure](../site/priority.html) and hear the same sentence move from the main model to the backup and then raw audio. [Measured quality](evidence/field/load.json) drops with load. |
| A5 | [Compare all six QNX presets](../site/compare.html#presets) blind in a kitchen or park. Carry the preferred settings into Studio. From Studio you can [send all 21 levels](../site/live.html) to the local development guest, check the readback and undo the change. [Every recording](evidence/field/presets.json) includes the gain vector. Nature requests four extra channels. |
| A6 | [The worker](../qnx/src/ai.c) reinitializes streaming state and withholds its first four steps. Try [eight word choices](WORD_RESULTS.md), [20 returns to service](evidence/field/plms.json) and [the audible transition](../site/index.html#fault). |

## B · Hearing profiles

| ID | What you can check |
| --- | --- |
| B1 | [C fitting](../core/fit.c) implements six NAL-R gain targets. The [second implementation](evidence/field/reference_guest.json) follows the PyClarity reference. |
| B2 | Move the level in the [compression plot](../site/results.html#fitting). The default four-band compressor differs from PyClarity by up to 7.60 dB in the measured curves. A separate reference mode reproduces the selected reference outputs. |
| B3 | [Limiter code](../core/limiter.c) and [attack results](evidence/field/output.json) cover peak, gain recovery, mute and invalid input. The −6 dBFS limit applies to digital samples only. |
| B4 | [Mild, moderate and sloping loss](../site/index.html#profiles) are simulated for six scenes each. Each mean improved. [Six individual pairs](evidence/field/profiles.csv) did not improve. |
| B5 | The [phone](../phone/index.html) steps through six frequencies per ear, shows the proposed settings and asks before applying them. [Muted browser checks](../tests/phone.cjs) exercise both response branches. No hearing threshold or clinical accuracy is established. |

## C · The independent warning path

| ID | What you can check |
| --- | --- |
| C1 | [Sweep and alternating siren tests](../site/warnings.html) include weak signals and decoys. The [event log](evidence/field/982451/alarm_route.csv) includes missed and late classifications. |
| C2 | [Three-beep and four-beep patterns](../core/confirmation.h) need time to accumulate. An open bypass can precede the correct name. One four-beep example never got the correct name. |
| C3 | The [horn experiment](../core/safety.c) is off by default. In [288 recorded clips](../site/recordings.html?clip=17124&test=horn), it named **0 of 31** horn files and marked two dishes and pans files as horns. Other detector responses opened the room on 15 horn files. No horns are scored in the original 500. A [separate model](../world/recordings/second/README.md) identified 12 of 20 new horns at the louder level. It missed its siren goal and stays offline. |
| C4 | [Mute everything](../site/guard.html). The confirmed warning substitutes the delayed stereo input for the mix for about two seconds after detection. The [output path](../core/pipeline.c) requests up to +3 dB through the limiter. This replaced the proposed 12 dB reduction of the model. [496 of 500](evidence/field/982451/alarm_route.json) met both correct classification and the full event RMS test, 495 in both ears. See the [zero extra gain control](evidence/field/982451-unity/alarm_route.json). |
| C5 | [One million host calls](evidence/field/safety_timing.json) measure the detector. The longest observed time was 86 µs. [Guest dispatch timing](evidence/field/safety_lane.json) is separate. Neither bounds all future executions. |

## D · Continuity

| ID | What you can check |
| --- | --- |
| D1 | [The output owner](../qnx/src/out.c) considers ready results on each 6 ms tick. [Long gaps](../site/faults.html) remain possible under virtualization even without dropped sequences. |
| D2 | The [equal-power transition](../core/ladder.c) lasts 96 frames. [Peak differences at joins](evidence/field/soak/transitions.json) are waveform checks. Audible clicks remain a listening question. |
| D3 | [QPLMS](../qnx/workers.plms) replaces unrelated model processes independently. [The lesson](CODELAB.md) follows one kill from the kernel event through a new worker’s first usable sample. |
| D4 | [Transport](../qnx/PROTOCOL.md) accounts for held input, late models, guest intervals and host returns separately. [Recorded queues](BUFFERS.md) and [two real browser sessions](evidence/field/monitor.json) test how much delay the browser can absorb. |

## E · QNX architecture

| ID | What you can check |
| --- | --- |
| E1 | [Guest source](../qnx/src) and [priority experiment](evidence/field/load.json) show why output runs at FIFO 62 with a separate detector at 63. CPU masks and fixed priorities do not reserve time on the Mac. |
| E2 | [Single-writer shared rings](../qnx/PROTOCOL.md) use bounded snapshots and pulses. Readers copy snapshots so an overwrite can be rejected. A completely copy-free path was dropped. |
| E3 | The [resource manager](../qnx/src/ctl.c) implements mix, preset, fit, stats, laws, chaos, tracks and horn. The phone and the shell use the same [settings parser](../qnx/src/common.c). |
| E4 | Both [restricted workers](../qnx/SECURE_STATUS.md) were denied all tested operations. Three memory denials returned EACCES. The original all-EPERM check fails. The development guest still has trusted services with broad privileges. |
| E5 | [Trace analysis](evidence/field/STREAM.md) separates release, model compute, output and packet timing. The published [incomplete recording](evidence/field/loaded/README.md) explains why missing observer records invalidate a timing claim. |
| E6 | [Inspect a kernel trace](../site/trace.html) directly in the browser. The [converter](../qnx/kernel_trace.py) and [block records](evidence/field/word-blocks.csv) support independent inspection. |
| E7 | [The appliance](../qnx/secure/appliance.sh) starts the app at boot. [The timer](evidence/field/quiet/boot.json) ends at the first nonzero returned PCM block. It includes connection setup. |
| E8 | [A QNX VirtIO sound driver](../qnx/audio/README.md) processes a clocked file source and returns stereo through QEMU. [Seven runs](../site/device.html) include an injected delay and combined faults. This smaller experiment excludes physical audio hardware. |

## F · Sources, playback and the Mac

| ID | What you can check |
| --- | --- |
| F1 | [206 scene recipes](evidence/field/scenes.csv) describe the six long rooms and 200 test mixtures. [Rebuild and verify](../world/recipes.py) the input, reference stems and dry speech. |
| F2 | [Credits by recording](../ASSETS.md) include LibriSpeech, CIPIC, AMI, Freesound, FSD50K and [generated signals](../world/synth.py). The source terms vary. |
| F3 | [The host bridge](../bridge/earshot_world.py) paces 96-frame stereo input from QNX returns. [Packet format and timing](../qnx/PROTOCOL.md) describe the two ports. |
| F4 | [Try a permitted recording](../site/live.html) locally or hear [three excerpts of a real AMI meeting](../site/index.html#meeting). Switch back to the [original room](../site/listen/ab.js) during recording playback. The [test](../tests/ab.cjs) checks both channels and verifies that switching leaves saved tracks intact. Automated microphone tests used a generated device. No private conversations were collected. |
| F5 | [Switch the hearing simulation](../site/lab.html#listen) or [compare without labels](../site/compare.html). MSBG illustrates a possible loss. [HASPI](evidence/field/hearing.json) scores the underlying recordings with a profile separately. |
| F6 | [The capture format](../qnx/PROTOCOL.md) saves the sent and returned sample streams separately. [The lesson](CODELAB.md) identifies the exact samples used in the restart example. |
| F7 | The [live player](../site/live.html) can use a system playback device. Automated checks ran muted. No on-ear demonstration or earbud performance claim is supplied. |

## G · The phone

| ID | What you can check |
| --- | --- |
| G1 | The [QNX-hosted controller](../phone/index.html) supports preset, individual gain, meters and a saved mix. [Pair a phone](PHONE.md) with a QR code and Mac approval for up to ten minutes. The optional [direct relay](../bridge/phone.py) grants access by URL. Both send controls over unencrypted HTTP on trusted private Wi-Fi. |
| G2 | The controller displays observed counters. The guest cannot know how many alarms existed in an unknown room. Only [labeled trials](evidence/field/982451/alarm_route.csv) can measure recall. |
| G3 | [Live telemetry](../qnx/src/common.c) distinguishes the model choice from the remaining output computation time. The latter excludes model and audio-device delay. |
| G4 | A second tap confirms a fault. [QNX fault controls](../qnx/src/chaos.c) and [guest checks](evidence/field/guest_contract.json) cover the effects, including a stopped monitor. |
| G5 | [The Fit tab](../phone/index.html) draws the profile and gain curves. [Reference comparisons](evidence/field/fit_curves.json) test the DSP independently. |
| G6 | Run `make compare` and use the phone to switch [recorded conditions](../bridge/comparison.py) without changing live gains. [Relay tests](../tests/remote.py) check sample alignment and restore the original selection. |

## H · Measurements

| ID | What you can check |
| --- | --- |
| H1 | [Speech and all 20 classes](../site/results.html#types) include negative results. [The 200 scenes](evidence/field/separation.csv) and separate balanced class tests use isolated source references. |
| H2 | [Thirty short rooms](evidence/field/scores.csv), [18 longer pairs](evidence/field/profiles.csv) and [the directional subset](evidence/field/direction_hearing.json) have different conditions. They cannot be pooled as listener outcomes. |
| H3 | [The stress driver](../qnx/endurance.py) mixes 1,000 process replacements with 1,000 stops and resumes. [The original checks](evidence/field/RESULTS.md) count every late interval. |
| H4 | [Two unperturbed 1,400-block runs](../site/listen/pressure/index.json) produced identical PCM. [The exporter](../web/load_demo.py) compares the buffers. Different fallback decisions under load can change samples. |
| H5 | [Guest release to output](evidence/field/soak/timing.json), [model time](evidence/field/STREAM.md) and host delivery measure different parts of the path. |
| H6 | [The phone](../site/loop.html) sends a cue and measures the second sweep through a [gated QNX return](LOOP.md). Synthetic echoes test the estimator. A real acoustic loop measurement remains open. |
| H7 | [Hear the load curve](../site/priority.html) with the audio, timing and quality from the same input. |
| H8 | The [delay test](../site/loop.html) compares speaker and earbud recordings with a silent control and exports the measured pairs. No physical Bluetooth measurement was made. |

## I · Deliverables

| ID | What you can check |
| --- | --- |
| I1 | [Project guide](../README.md) and [evidence map](evidence/README.md). |
| I2 | [Setup, demo, audit, gate and fresh qualification](../BUILD.md). A failed target stays a failure. |
| I3 | [Interactive listening room](../site/index.html) and [offline edition](../site/offline.html). The offline edition includes a smaller selection. |
| I4 | [Build](../BUILD.md), [assets](../ASSETS.md), [limits](../LIMITS.md) and [credits](../CREDITS.md). |
| I5 | [Submission copy](DEVPOST.md) and local film package. Public hosting is separate. |
| I6 | [QNX lesson](CODELAB.md), with two packaged recordings and an optional live rerun. The [rules](RULES_CHECK.md) accept a tutorial URL. |
| I7 | [Community drafts](../contributions/README.md) include a qnx-hvf test case and an upstream model export patch. The [four export checks](evidence/field/onnx_example.json) ran locally. No external report or pull request has been sent. |

## Work beyond the brief

* [Try four audiobook excerpts](../site/recordings.html#books) from a [check of 5,323 files](../world/recordings/readers/RESULTS.md). Hear what reached the output while every slider was muted.
* [Find a word](../captions/RESULTS.md) in the stopped tracks. Select a machine guess from either clip to hear the same moment in both. [Compare 120 guesses](../site/lookup.html) to the words the reader actually said.
* [Compare two ways of restarting](../site/return.html). Listen before you reveal which version could recover the model’s recent state. The [paired test](../recovery/RESULTS.md) includes the additional time spent on backup.
* [Place a sentence in the kitchen](../site/kitchen.html). Try three voice levels with a recorded example, run a local browser model or use the development guest for [a restart at a time you choose](../web/kitchen/RESULTS.md).
* [Remove a passing siren](../site/passing.html). Compare [57 pairs](../direction/WITHOUT_SIREN_RESULTS.md) and listen for [other sounds](../site/passing.html#opening) that could still open the detector.
* [Mix a personal recording](STUDIO.md) with 20 faders without installing a guest. [Save an editable HTML copy](../site/studio.html#save-project) and adjust its mix without a model or network connection.
* [Find one voice](../site/table.html) at a table using a short mono recording. The [three-seat experiment](../direction/TABLE.md) uses measured ear responses. The guest receives only the complete stereo mixture when you explicitly request a local check.
* [Follow eleven phone taps](../site/taps.html) with the original stereo streams, all 6,500 decisions and two full screenshots per action.
* [Compare six routes](../site/front.html#conversation) in a café or kitchen. The [170-room comparison](../direction/CONVERSATION_RESULTS.md) keeps the warning override in the audio and shows exactly when it was active.
* [Listen once](../site/session.html) across 24 distinct readers, with a separate practice clip and [four balanced forms](LISTENING_SESSION.md). No human results are claimed.
* [Repeat the last two seconds](REJOIN.md) while a recording keeps playing, then catch up over ten seconds. The [signal checks](REPEAT.md) include stereo timing, pitch and a repeat that ends with a manual jump.
* [Inspect and save a restart](LAST_TAKE.md) from the live controller. Reopen the sound and guest decisions together offline. Both guest engines support it.
* [Test the one-core speech engine](../site/compute.html) against ONNX Runtime on the same conversation. The [crossover results](../models/c_infer/accelerate/RESULTS.md) separate model time, guest gaps, missing completions and CPU use.
* [Face forward](../site/front.html) tests direction using a trained low-cost stereo estimator. The [failure cases](../direction/FINDINGS.md) show the price of facing the wrong way.
* [Follow a voice through a turn](../site/turn.html) starts with a noisy conversation and can decline when uncertain. Listen to a wrong match as well as a success. [The protocol](../direction/TURNS.md) separates guest-only inference from a two-model host alternative.
* [In-tab speech separation](../site/focus.html) and optional eight-second replay in the [live room](../site/live.html) let a listener work with their own material. The two routes have different privacy boundaries. [Replay a few words](REPEAT.md) slows the same passage in both versions or plays just the processed result twice.
