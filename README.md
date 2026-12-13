# Earshot

**Turn down the dishes. Keep the next word.**

[Listening room](site/index.html) · [Pocket demo](site/offline.html) · [QNX codelab](docs/CODELAB.md) · [Results](docs/evidence/field/RESULTS.md) · [Build](BUILD.md)

In a noisy kitchen, increasing the volume brings up every pan and plate. Earshot gives a listener separate control over speech and the rest of the room. What happens if the AI bringing out the voice dies halfway through a word?

We stopped it during **“sail.”** You can listen to the recording, zoom into that syllable and follow the decision across four virtual CPUs. A process inside QNX had one speech estimate ready. A second model covered the next 24 blocks. The new main worker returned to the mix 154 ms after the kill request.

Earshot is an open hearing research prototype for testing speech processing and failure recovery. It runs on QNX 8.0 inside QEMU on an Apple Silicon Mac. We have no clinical or wearable validation. Never rely on it for hearing protection, alarms or medical care.

## Try it in a minute

[![The Kitchen 14 player asks a question and lets you switch between the same sentence in three mixes.](site/screens/demo/01-room.png)](site/index.html?scene=14)

Download [the single HTML demo](site/offline.html) and open it in a browser. For all the recordings, run `python3 -I -S bridge/gallery.py` from the checkout. [The recorded version](BUILD.md#listen-without-a-guest) needs only Python 3.9 or newer. Start at low volume.

1. **How soon can they send for him?** Press **Play both** in [Kitchen 14](site/index.html?scene=14). The same moment plays twice at matched loudness through a simulation of moderate loss. Turn the simulation off or try fitting alone. Then [compare six details blind](site/compare.html#words).
2. **Can you follow the same person?** [Put your voice at a table](site/table.html). Start with the example, then replace one speaker with a short mono recording. Try all three seats without restarting the sentence.

   [Turn away from one reader](site/turn.html) while both keep talking. Hear a useful match, a refusal and a wrong voice. In the [AMI meeting](site/index.html#meeting), press **Listen**. Open **Read along** and **Replay a few words**. Select a line to hear it twice, first at the table and then through Earshot. Try 0.65× if you missed a word.
3. **Can you hear when the model stops?** [Play the sentence](site/index.html#fault) and mark where you hear a change. Reveal the handoff. Compare your mark with the actual backup interval at quarter speed, then [choose the word](site/trace.html#choose-word). All [eight recordings](docs/WORD_RESULTS.md) include a fresh QNX restart, audio and kernel trace.
4. **What does mute leave behind?** [Try a siren or a doorbell](site/guard.html). Then play the [passing ambulance](site/recordings.html?clip=378257) and switch to **All sliders muted**. The entire ambulance recording disappeared.
5. **What changes when you tap?** [Replay the phone](site/taps.html) through eleven actions on a real QNX run. Change the mix, choose a profile and stop the main worker. Compare the input with what came back at that exact moment.

**Try a sentence of your own.** [Put it in the kitchen](site/kitchen.html). The player mixes a two- to six-second clip with the same clatter. Compare the voice alone, the kitchen and the result without losing your place. With the local development guest, pick a point in your sentence and request a real worker restart. The [recorded examples](web/kitchen/RESULTS.md) need no microphone or guest.

If you have a few more minutes, [try 24 new readers](site/session.html). The mix and answer choices stay hidden until you have heard each sentence. Answers stay on this device. The [four balanced forms](docs/LISTENING_SESSION.md) are an exercise for testing Earshot. No human results are claimed.

In a local [QNX session](site/live.html), play a recording and press **Repeat 2 s**. You hear the missed words again while QNX continues processing. Playback [catches up over ten seconds](docs/REPEAT.md). For a close comparison, **Last phrase** stops the session and keeps up to eight seconds from both tracks. On a prepared development guest, [check the words](captions/RESULTS.md) after stopping and select a guess to replay that moment in both recordings. [Whisper found the target phrase](site/lookup.html) on 14 of 24 questions with either input, including one gain and one loss.

The [public listening room](https://vasubansal7576.github.io/earshot/site/) follows the published branch. To reproduce the results below, use the recordings and code from this checkout.

## Technological implementation

[![The guest trace lines up the output decisions with four virtual CPUs during a real worker restart.](site/screens/demo/04-kernel.png)](site/trace.html)

One block is 96 stereo frames at 16 kHz, or 6 ms. The two speech models run in parallel. The output process accepts a result only if it belongs to the right block, is finite and arrived by its deadline. It never waits for either worker. The independent warning detector can substitute the stereo room. Fitting, compression and a digital limiter follow the decision.

| Inside QNX 8.0 | What to inspect |
| --- | --- |
| [Input](qnx/src/io.c) | A monotonic timer, pulses and single-writer shared rings separate the FIFO 61 audio clock from the FIFO 30 TCP transport. |
| [Warning detector](qnx/src/safety.c) | FIFO 63 on CPU 0. A separate C detector examines the original signal before any gain control. |
| [Output](qnx/src/out.c) | FIFO 62 on CPU 0. This process alone commits the mix. The [signal path](core/pipeline.c) can use main, backup or aligned room audio. |
| [Main and backup models](qnx/src/ai.c) | FIFO 20 on CPUs 1–2 and FIFO 21 on CPU 3. UW Aurchestra runs through ONNX Runtime for QNX. [QPLMS](qnx/workers.plms) replaces failed workers. The first four steps rebuild model state. |
| [Control](qnx/src/ctl.c) | A resource manager exposes `/dev/earshot`. The guest also serves the [phone app](phone/index.html). Browser and shell requests use the [same parser](qnx/src/common.c). |
| [Confinement](qnx/SECURE_STATUS.md) | A security policy and read-only mappings limit both workers. All tested forbidden operations were denied. Three memory denials returned `EACCES` where the original check required `EPERM`. |
| [Faults](qnx/src/chaos.c) and [traces](qnx/src/trace.c) | Kill or pause a real process, apply load, inject a gain spike and reconcile the mixer log with [QNX kernel events](docs/evidence/field/word_kernel.json). |
| [VirtIO sound](qnx/audio/README.md) | A separate QNX user-space driver exchanges clocked stereo input and output with a QEMU sound device. [Inspect seven trials](site/device.html) and hear the combined faults. The regular app uses TCP. |

The Mac supplies recordings or an explicitly selected microphone, builds test scenes and measures returns. The browser provides playback, analysis and optional local processing. [Build identity](docs/evidence/field/build.json) records the deployed application. [Environment and package versions](BUILD.md#recorded-environment) identify the SDK, target and compiler.

## Design

[Studio](site/studio.html) mixes 20 estimated sound classes and a room remainder from real guest renders. [Compare the six presets](site/compare.html#presets) without labels, reveal both settings and carry the preferred gains into Studio. The live phone mixer uses a smaller model. Across [100 live mixtures](docs/FADER_RESULTS.md), a +6 dB request raised the named sound in 98 and reached within 2 dB of the setting in 34. The median change was +3.35 dB.

With a [prepared guest](BUILD.md), launch [Live.command](Live.command). Start with a recording. A phone can change the mix, watch the levels, inspect the six-frequency profile for each ear and request a fault. The optional eight-second replay keeps recent audio in the current tab. The preference exercise is uncalibrated.

Bring a recording to [Studio](site/studio.html#personal) for all 20 faders or [focus on speech](site/focus.html). Both can run in the browser without QNX. They verify the model before processing your audio locally. [Save an editable copy](docs/STUDIO.md) to reopen the mix offline. It includes the original audio and muted channels. The separate Local QNX route sends audio to the guest on the same Mac. [Processing boundaries and privacy](LIMITS.md).

## Potential impact

A hearing research team can compare a model with fitting alone on exactly the same sentence. They can replay a failure, isolate the relevant block and try a different mix. The examples expose both promising and disappointing results.

| Question | What we measured |
| --- | --- |
| Did modeled speech intelligibility improve? | [30 six-second scenes](site/index.html#study), one moderate profile. Mean HASPI was **0.537** for the room, **0.501** for fitting alone and **0.598** for Earshot. Twenty improved over the room and ten got worse. Compare [Kitchen 08](site/index.html?scene=8) and [Café 12](site/index.html?scene=12). |
| Does the result hold across profiles? | In [six longer scenes](site/index.html#profiles) the mean improved for each of three profiles. Twelve of 18 individual pairs improved. These are predictions. No listener provided a score. |
| Do two filters work better together? | [170 more rooms](site/front.html#conversation) compared five versions of each scene. Combining direction and speech beat speech alone in 79. In the 57 rooms with competing conversations, the mean difference was [−0.00032 HASPI](direction/CONVERSATION_RESULTS.md). It stays optional. |
| Can a warning survive mute? | In [500 generated events](docs/evidence/field/982451/alarm_route.json), 499 were named correctly. Of those, 496 also reached the input RMS over the active event. The detector can react seconds late. |
| What happens without a siren? | In [57 paired conversations](direction/WITHOUT_SIREN_RESULTS.md), the combined filter beat speech alone 30 times and lost 27. The average difference was near zero. In [Café 78](site/passing.html#opening) the first voice alone triggered the siren label. |
| What about other recordings? | In a [separate test of 288 FSD50K clips](world/recordings/README.md), the detector opened on 24 of 34 siren files and gave the siren response on 20. The experimental horn rule never gave a horn response on the 31 vehicle horn files. [Inspect the misses](site/recordings.html?clip=378257). |
| Can a voice get through mute? | With all faders muted, the detector opened on [59 of 5,323 audiobook recordings](world/recordings/readers/RESULTS.md). [Listen to one](site/recordings.html?clip=10004131) where it opened twice. These recordings may contain other sounds. |
| Would a second detector help? | On [331 new files](site/recordings.html#second), adding YAMNet at the higher test level identified 12 of 20 horns instead of zero. It still named only 14 of 16 sirens, the same as the original. [Four of five conditions passed](world/recordings/second/README.md). This experiment leaves the live audio unchanged. |
| Did the output meet every deadline? | The [dedicated trial](docs/evidence/field/quiet/endurance.json) and [mixed-use trial](docs/evidence/field/soak/endurance.json) each returned **1,000,000** blocks in sequence with **1,000 kills** and **1,000 pauses**. None were entirely zero. The dedicated run had [239 intervals over 12 ms](site/faults.html). At least one occurred in 45 restart windows. The longest interval was 54.83 ms. The mixed-use run had 152. |
| Did it reproduce? | A [fresh build](docs/evidence/recheck/README.md) replicated the 20 of 30 hearing result. It passed **14 of 18 checks**, down from **15**. One more test missed its target under CPU pressure. [Inspect both runs](site/endurance.html#rebuild). |
| How fast is the model? | [Main-model p99](docs/evidence/field/STREAM.md) was 2.658 ms in isolation and 4.577 ms for the first 100,000 completed steps in a paced stream. The latter missed the separate 4.5 ms goal. Neither number is time to the ear. |
| Can one core do it? | [Four fresh boots](site/compute.html) compared the default engine with an optional Arm implementation. Main p99 fell by **28.0%** and **26.0%** in paired runs. Mean QEMU CPU use fell by 26.1%. [Long output gaps remained](models/c_infer/accelerate/RESULTS.md). |

## Innovation and AI creativity

A speech separator can leave two competing voices equally prominent. We trained a [4,027-coefficient directional filter](direction/PROTOCOL.md) to use the difference between two ear signals. In the [offline turn experiment](direction/FINDINGS.md), QNX used direction and speaker matching to find the original reader after the view changed. It made 104 useful selections and declined 56 times when the reader stayed. It selected a voice twice in 160 trials after the reader left. An alternative Mac pipeline made more useful selections and also made mistakes.

When the speech model dies, the new process has lost the start of the sentence. A [separate QNX experiment](recovery/RESULTS.md) gave the replacement a recent copy of its working memory. [Listen blind](site/return.html) before revealing the versions. It improved the paired speech score for 11 of 12 readers and 12 of 12 on a second run. The typical handoff took three more blocks on backup. In [one quiet example](site/return.html?take=r14-soft-600&test=2), recovery still lost 12.13 dB against the uninterrupted take.

On the [same sentence under load](site/priority.html), target SI-SNR fell from 7.87 to 5.55 to 1.67 dB as the backup and room carried more of the output. The listener can hear the cost of keeping the audio moving.

## Verify it

```sh
make lesson
make audit
```

The lesson needs Python 3.9 or newer. The audit needs Node.js and uv. It rechecks the recorded measurements without a VM. The [18 acceptance checks](docs/evidence/field/RESULTS.md) include failed targets. [Fresh qualification](BUILD.md#fresh-qualification) builds its own guests and measures again without copying results.

[56 features and their status](docs/FEATURES.md) · [Evidence index](docs/evidence/README.md) · [Limits](LIMITS.md) · [Project story](docs/DEVPOST.md) · [Credits](CREDITS.md) · [Audio rights](ASSETS.md) · [MIT licence](LICENSE)

QNX Global Hackathon · Robotics & Medical. Earshot’s original code is MIT licensed. The SDK, models, recordings and third-party components retain their own terms.
