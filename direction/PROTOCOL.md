# Face forward · evaluation plan

The goal is to help a listener follow the person facing them in a noisy room. A voice detector can separate speech from music while retaining every other talker. This second, optional mode uses the differences between a pair of ear-spaced microphones. It has no enrollment sample. It cannot infer who a user wants to hear.

We trained the 4,027 coefficients in [parameters.inc](parameters.inc) before generating the following challenge. The input generator, trained model, 64-frame delay, power-based bypass and evaluation groups are fixed. This is a development experiment independent of the original 18 rows. It must not replace the café scores from the original runs.

## Challenge

* Use [scenes.py](scenes.py) with split `challenge`. Generate 180 six-second mixtures with seeds 771043 to 771222 inclusive. Draw speech from LibriSpeech test-clean. The model used dev-clean. Hold out CIPIC subjects 012, 015, 017 and 018 from training and validation. The three heads in the original 200 worlds also stay out of model development. Source utterances can repeat within each split.
* Report six groups of 30 independently. A centered talker competes with side talkers. A slightly off-center talker competes with side talkers. Four competing voices and strong reflections test diffuse speech. A speaker alone tests distortion. A desired speaker to one side with a distractor in front tests the wrong direction. Two frontal speakers test an ambiguous direction.
* Use the stereo target after its simulated room response, averaged across ears. The baseline is the same average across the full mix. The estimate is one channel. Compare every 96,000-frame clip over the same 95,936 valid positions, discarding the first 64 estimate frames and the last 64 original frames. Use direct SNR and scale-invariant SNR. Report absolute scores, paired changes and counts, including losses. Do not tune on these results.
* Compare the native AArch64 QNX helper with the host and browser implementation. Check sample count, finite values, bounded level, maximum absolute discrepancy below 0.0001 and aggregate SNR over 80 dB. Measure elapsed time inside each QNX call separately from the SSH data transfer.
* For a listening check, take the first six examples in each of the first three groups, without selecting by score. Send each through the standard QNX speech route and the forward option. Set both to a moderate fit, speech 0 dB and room −14 dB. Score the original mix and both delivered outputs with HASPI v2 on the same 174-frame-trimmed interval. All warnings, late candidates and backup decisions stay in the returned samples. These are simulations with separate reference stems, not listener trials.
* Repeat the six original 30-second demos across the three profiles using the forward option. This last comparison is exploratory because the existing demos informed the idea and the mix changes. Keep the original outcomes and include the off-axis and alarm-heavy rooms.

## Limits

The training task uses a restricted target-angle range, a small set of head responses and simulated reflections. The solo group starts very close to the reference and makes tiny residual differences conspicuous. Report how much target signal remains. Test duplicated mono separately and prevent it from selecting a direction. The original stereo sound must always reach the independent QNX monitor. Loudness in the room and hearing benefit for an individual cannot be inferred from these measurements.
