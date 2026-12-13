# What the evidence can tell you

Earshot is research software for comparing hearing algorithms and investigating failures. **Never depend on it for medical care, warnings, hearing protection or communication in hazardous situations.** There is no clinical study, calibrated output or physical wearable test. Start at a low volume. The demonstrations contain sudden tones and changes in level.

The [scorecard](docs/evidence/field/RESULTS.md) and [test inputs](docs/evidence/README.md) describe the recorded build. Measurements are for Earshot on one Mac. They do not characterize other QNX systems.

## A complete recording can still contain late sound

The regular signal path runs in a four-vCPU QNX 8.0 AArch64 guest on an M4 MacBook Air with QEMU/HVF. Timing in this VM includes scheduling outside the guest.

| Clock | What it measures |
| --- | --- |
| Audio content | 96 stereo frames at 16 kHz take **6 ms** to play. The normal path aligns the model and room by 64 samples. The standard fitted path adds 110 samples of group delay from the 221-tap filter, for 174 samples or **10.875 ms** of signal delay. [Calibration](qnx/HASPI_CAPTURE_REPORT.md) |
| Model computation | Main p99 was 2.658 ms in isolation. The first 100,000 completed main steps under paced streaming reached 4.577 ms. The time excludes model work that never produced a result. [Complete stream accounting](docs/evidence/field/STREAM.md) |
| Optimized speech | [Two paired comparisons](models/c_infer/accelerate/RESULTS.md) used separate guest boots. Faster model steps left 13 and 20 long guest intervals in the two Arm runs. CPU time across a VM cannot predict the battery life of a device. |
| Guest output | The interval between consecutive completions includes any held inputs. The [fault ledger](site/faults.html) preserves intervals above 12 ms. Late dispatches count even when the first missed deadline originated outside QNX. |
| Host return | The recorded TCP clock includes buffering, the VM and host scheduling. Packets can arrive in groups after a stall. [Protocol](qnx/PROTOCOL.md) |
| Listening | Playback reserve adds delay. [Queue replays](docs/PLAYBACK.md) use recorded arrivals and simulated Web Audio callbacks. They cannot establish acoustic delay or detect every audible glitch. A [marker test](bridge/loop_delay.py) needs a separate, physical recording for that question. |

A file can play continuously after a run whose output stopped arriving on time. The [restart recording](site/index.html#fault) preserves the 1,400 returned source blocks in order. The timeline also contains three held ticks and two guest finish intervals longer than 12 ms. Source-only comparisons show three such gaps when the held ticks are removed. [The exercise](docs/CODELAB.md) explains why. A nonzero digital block can be perceptually silent. A waveform continuity check cannot establish the absence of clicks.

The [mixed-use run](docs/evidence/field/soak/endurance.json) and [dedicated run](docs/evidence/field/quiet/endurance.json) have different host conditions and spin settings. We counted 152 guest intervals above 12 ms in mixed use and 239 on the dedicated run. At least one such interval occurred in 29 and 45 restart windows respectively. Their worst intervals were 47.68 and 54.83 ms. A difference between them cannot identify a single cause. See the [controlled clock study](infra/hvf/README.md) and [trace transfer experiment](docs/TRANSFERS.md). The [VirtIO driver](qnx/audio/README.md) uses a virtual device and file endpoints on a separate guest. Its timing cannot be transferred to the TCP application or Bluetooth earbuds.

In a [third run on a rebuilt guest](docs/evidence/recheck/README.md), 205 intervals exceeded 12 ms. The longest guest interval fell to 25.72 ms while the longest wait between packets arriving on the Mac rose to 161.11 ms. Under a separate high CPU load, an input took more than 12 ms to reach the output once. The fresh build passed 14 of the original 18 checks, one fewer than the first build.

## A missed alarm can matter more than the mean

**A passing ambulance can disappear entirely.** All 1,880 blocks of [this recording](site/recordings.html?clip=378257) stayed muted. In [288 recordings from seven FSD50K labels](world/recordings/README.md), 10 of the 34 siren files never opened the room. Only 20 produced a siren response. The optional horn rule named none of the 31 horn files and marked two dishes and pans clips as horns. Fifteen horn files opened on other responses. File labels describe whole clips, which can contain several sounds at once. These counts cannot predict whether someone would hear a particular vehicle.

Mute can also open on an ordinary recording. With every fader muted, the default detector opened on [59 of 5,323 audiobook recordings](world/recordings/readers/RESULTS.md) and gave a siren response on 37 of them. We did not screen these for background sounds. [Hear the examples](site/recordings.html#books).

The [second detector](world/recordings/second/README.md) flagged that ambulance 780 ms into the file. The model also missed eight of 20 horns in a separate check at −12 dBFS. It runs as an offline experiment. The flags neither restore the audio nor establish that a listener would have time to react.

The detector can open a stereo bypass before it knows the name of a warning. It can respond late, open on unrelated sounds or choose the wrong pattern. In the [500-event test](docs/evidence/field/982451/alarm_route.csv), with every fader muted, it opened for all 500 and named **499** correctly. One four-beep warning never received the right name. The p99 time to a correct name was **3.767 seconds** among successful classifications. The original 50 ms recognition ambition remains unmet.

* **496 events** had both the right name and output RMS at least as high as the input over the active event. **495** met the level criterion in both ears. An average over the event can mask the loss of its beginning.
* The bypass requests up to 3 dB of additional gain through the limiter. The [same test without extra gain](docs/evidence/field/982451-unity/alarm_route.json) had no event meeting both criteria. This is a signal-level measure. Amplification cannot recover a lost onset.
* After removing the generated siren in [57 rooms](direction/WITHOUT_SIREN_RESULTS.md), one still opened. The first voice in Café 78 reproduced the siren label by itself. The detector can interrupt a conversation even when no alarm was added.
* [One generated hour](docs/evidence/field/negative-982451.json) produced one false opening. It reused 66 backgrounds. An earlier detector and hour used different material. No operating rate in real traffic, music or speech follows from either experiment.
* The [86 µs maximum](docs/evidence/field/safety_timing.json) measures compute time for one detector call on the host. Waiting for enough waveform evidence to recognize a pattern takes longer. The optional horn mode remains experimental and is outside the 500-event study.

[Hear the misses](site/warnings.html) or [change the background level](site/guard.html). The −6 dBFS [sample ceiling](docs/evidence/field/output.json) limits digital samples at the output process. It does not bound intersample peaks, amplifier gain, headphone sensitivity, acoustic pressure or exposure time.

## The scores describe these scenes

[HASPI v2](docs/evidence/field/hearing.json) compares a dry target reference at a calibrated reference level with the original or processed recording. We use the CEC2 better-ear convention. The Clarity MSBG simulation and constant-gain loudness matching are for listening. The scoring step precedes both.

| Moderate profile, 30 six-second scenes | Mean score | Paired difference for Earshot | 95% paired bootstrap interval |
| --- | ---: | ---: | ---: |
| Original room | 0.5370 | +0.0609 | +0.0075 to +0.1204 |
| Fitting alone | 0.5006 | +0.0973 | +0.0552 to +0.1558 |
| Earshot | 0.5979 | — | — |

Earshot scored lower than the original in 10 scenes and lower than fitting alone in seven. In [18 longer comparisons](docs/evidence/field/profiles.csv) it improved 12. Resampling scenes cannot establish a population benefit. The simulation uses a limited set of rooms, speech sources and measured ear responses. A [recorded meeting](site/index.html#meeting) gives a listening example with real overlap and reverberation. Its headsets are a different recording perspective. They are unsuitable as an anechoic reference.

The six-frequency NAL-R design matches its target gains. The default compressor differed from the selected PyClarity reference by up to 7.60 dB on the measured curves. The [separate reference mode](docs/evidence/field/reference_guest.json) has a closer match. The phone's tone and preference settings have no calibration. No hearing threshold, diagnosis or treatment recommendation follows from them.

## Separation and attention can fail

* The main speech estimate is mono. Copying it to both channels does not preserve the original spatial cues of a separated voice. The room remainder is stereo. Muting one estimated class may change several sounds or leave much of the selected sound. [See the fader study](docs/FADERS.md).
* The phone's [suggested controls](docs/evidence/field/SHORTCUT_PROTOCOL.md) trade fewer false labels for more missed sounds. They have no authority over the warning path.
* [Face forward](direction/PROTOCOL.md) assumes the desired speaker is close to the front and needs meaningful stereo cues. A duplicated mono microphone cannot supply them. The off-axis challenge demonstrates what goes wrong when the assumption fails.
* [Follow a voice](direction/FINDINGS.md) compares two fixed views with a known change time. It processes an entire excerpt offline and can accept the wrong voice after the chosen person leaves. Continuous head motion, live identity tracking and recognition of people in a new room remain untested.
* In [Your voice in the kitchen](site/kitchen.html), a mono reference plays equally on both channels over one fixed background. A closer match to that recording can also mean a closer match to its noise. The score cannot tell you whether a person noticed the restart or understood the words.
* The [audio parity result](docs/evidence/field/parity.json) covers the checked output trajectories. Earlier comparisons found larger [recurrent state differences](models/REPORT.md). The numerical checks are finite and input-specific.

## Privacy, scope and access

Studio’s [editable HTML export](docs/STUDIO.md) contains the original stereo sound and every estimated channel. Anyone with the file can isolate a voice you muted. It also includes the chosen profile, fader positions and playback position. A stereo WAV export contains only the rendered audio, which can still include leaked or restored sounds. Only open HTML files from trusted sources.

Use audio you have permission to process. The public [speech mixer](site/focus.html) can fetch a model from Hugging Face. File audio stays in the tab. The [live route](site/live.html) sends chosen audio through a local service and the QNX guest. Recent-audio replay is optional. [Room.command](Room.command) deliberately writes a local recording after confirmation. Stopping playback does not delete exported recordings, generated evidence or user downloads.

[Word lookup](captions/RESULTS.md) is optional and only available after stopping. It can guess the wrong word, person or time. In 24 questions the chosen answer appeared alone among the alternatives on 14 with either room or speech. They disagreed twice. With explicit permission, both saved clips go to the Mac service and local QNX guest again. Closing the result cannot recall audio already sent. The helper writes neither audio nor guesses to disk.

The [state recovery experiment](recovery/PROTOCOL.md) keeps recent neural state in volatile memory that could carry information about a voice. It uses only the published kitchen mixtures in a separate guest. We have no basis for using it with personal audio or assuming it protects against a faulty model.

For a personal kitchen take the tab prepares the mix. Only a separate local Run action with consent sends that stereo mix to the Mac service and QNX. The reference stays in the tab. The guest log keeps time, decisions and block peaks. A saved kitchen WAV contains your voice. Clearing your recording in the player cannot recall files you saved.

The [phone delay test](docs/LOOP.md) records locally after permission. Its Mac counterpart passes at most six 24 ms microphone windows to the guest. Other sounds can occur during those windows. A change in acoustic delay includes all changes to the route. No physical earbud measurement is claimed.

Use only trusted private Wi-Fi for the [phone controls](docs/PHONE.md). Both relays use unencrypted HTTP. The listening room requires approval, limits the invitation to ten minutes and permits mix changes and worker faults. Anyone with the separate `make phone` link can use those controls until you stop the relay. Closing either link leaves any changed settings in place. The [worker policy](qnx/SECURE_STATUS.md) limits the two inference processes. The guest still has trusted privileged services, including SSH. Three memory protections returned `EACCES`. The strict all-`EPERM` requirement remains failed even though the attempted operations were denied.

For previous recordings and changes of method, see [the archive](docs/evidence/README.md#earlier-builds). Headline figures from those builds do not apply to the current guest.
