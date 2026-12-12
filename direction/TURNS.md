# Following one voice after a head turn

[Listen](../site/turn.html) · [Paired decisions](../docs/evidence/field/turn_trials.jsonl) · [Results](../docs/evidence/field/turns.json) · [Recorded QNX mixes](../docs/evidence/field/turn_qnx.json)

A front-facing filter can help when several people are speaking. It can also drop the person you wanted as soon as you turn. This experiment asks whether the first few seconds of a noisy conversation are enough to keep that person in focus. It separately tests the cost of matching someone else when the person has gone.

## Using it

Open **Follow a voice** from the local listening room. Record with stereo microphones spaced like ears and obtain permission from everyone in the recording. Start facing A while B is also speaking. After three, four or five seconds, face B. Mark when you turned. Earshot uses the following 1.5 to 12 seconds for matching. It cannot sense your gaze. Simultaneous voices from the same direction, ordinary music mixes and handheld phone microphones can give misleading results. A mono file cannot be used.

The short file goes over loopback to the private development guest. A transient AArch64 program uses the regular `earshot_ai_t` role, UID/GID 65534, and inherited standard streams. The operator checks the hashes of the program and pinned WeSpeaker model. Those two files live in a temporary directory until the request finishes. Recording samples and voice vectors are held in memory. The normal interface returns a single mono estimate or declines. It provides no identity, voiceprint or probability of identification.

The mixer receives the original stereo sound independently of the optional estimate. A timely BIG decision lets the estimate enter the mixer. SMALL, RAW, the independent warning monitor, fitting and the digital limiter still apply. The comparison is for short recordings. Preparing a match takes seconds. The six-millisecond audio path never waits on the matcher.

## Frozen test

Use two sets from [the deterministic generator](turn_scenes.py). The development set uses all 40 LibriSpeech dev-clean readers and four validation heads from the directional study, with 80 conversations starting at seed 620300. Use it to explore rejection thresholds. The follow-up uses 40 different test-clean readers and the four CIPIC head responses 012, 015, 017 and 018, with 160 conversations starting at seed 733940. These readers and heads were not used to fit the directional network. The public speech models are third-party checkpoints. The test does not establish their training history.

* A and B read different sentences at the same time. A starts within 9° of center. The listener turns 42–66° toward B. The recording has two fixed views with fresh utterances and simulated reflections. It contains no continuous head tracking.
* Cross A’s level relative to B at −3 or +3 dB in each view. Each reader is A once in each of the four combinations. Rotate three-, four- and five-second opening lengths. The second view lasts six seconds.
* Generate two endings for every opening. In one, A and B continue. In the other, C replaces A in the same seat while B stays. All six utterances within a trial are different. A recording or reader may recur in other trials.
* In the two host controls, SepFormer separates the same second view into two candidates. Match their WeSpeaker embeddings once with the original mixed opening and once with the QNX forward estimate. Select a candidate if its cosine similarity is at least 0.50 with at least 0.16 separation from the alternative.
* In **Follow A**, QNX computes two signals per view, the [forward estimate](PROTOCOL.md) and the center mix minus that estimate. The residual in the first view is evidence for the *competing* voice. Use a native 80-bin log-Mel front end and ONNX Runtime to compare both new candidates against both opening signals. The higher target score must reach 0.48, exceed the same candidate’s competitor score by 0.18, and beat the other candidate’s target score by 0.10. Otherwise decline. Score the actual QNX decision. Retain the reference decision, cosine errors and the difference between the selected samples on the two platforms.
* For each method, count a helpful result only when target SI-SNR increases over the unprocessed center mix and the estimate favors A over B by at least 3 dB in SI-SNR. The references are the isolated voices after simulated room and microphone responses. Report all selected, declined and helpful counts plus occasions where B was louder by this measure. Report mean and median improvement among selected voices only. Every selection when A is absent counts as an error. No retraining on the test set.
* Report request timing from the Mac and processing times in QNX separately. Each request starts a new worker. The test copies and verifies the binaries and model once per series. The interactive version also pays that transfer cost for each submitted clip. No speaker, microphone, Bluetooth or human listening measurements are implied.

## Examples and reproduction

In ascending seed order include the first helpful choice, the first choice that falls short, the first decline with A present, the first false match after A leaves and the first correct refusal after A leaves. Omit categories with no examples. This deliberately shows failures. The demonstration gallery cannot estimate how often they occur.

For each example run the original inputs again. Verify the selected PCM against the benchmark before mixing. Capture Face forward and every available Follow A output through the same QNX port, moderate profile, speech at 0 dB and the rest at −14 dB. Keep the first complete recording, including any fallback. The site aligns 174 samples of filter delay and attenuates each version to a shared RMS. The WAVs retain the unmodified return. “A alone” plays the isolated reference, with silence after A leaves.

```sh
bash direction/build.sh host
bash direction/build.sh guest
bash direction/talker/build.sh host
models/.venv/bin/python direction/talker/compare.py
bash direction/talker/build.sh guest
models/.venv/bin/python direction/turn_bench.py test
world/.venv/bin/python direction/turn_results.py
models/.venv/bin/python direction/turn_examples.py
world/.venv/bin/python direction/turn_record.py
world/.venv/bin/python web/turn.py
world/.venv/bin/python direction/turn_results.py --check
world/.venv/bin/python web/turn.py --check
```

Use the pinned software and local checkpoints in [BUILD](../BUILD.md). Run new recordings in a working copy with the previous turn evidence archived. Check the published decisions with `--check` without replacing them.
