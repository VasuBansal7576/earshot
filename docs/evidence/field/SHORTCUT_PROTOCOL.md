# Sound shortcuts on the phone

The first [meter experiment](METER_PROTOCOL.md) identified a limitation. Nearby faders often carry leaked sound. Ranking only by level can fill the screen with misleading names. A global 3 dB margin reduced false suggestions but also hid more true labels.

This follow-up asks whether level differences and a short history improve the tradeoff. A suggestion is a shortcut to a fader. It cannot enable or suppress warnings, choose the audio path, or move the slider itself. The safety monitor has its own input, code and process.

## Development

Use all 200 mixtures and the archived QNX readings from the first experiment as development data. We explored several features, memory lengths and thresholds using five-fold splits grouped by scene. These results informed the rule. They are not validation results. Freeze the version in the phone before generating the following set.

At each sample, use the current 20 estimates, their relative levels, the difference from other members of the same five-channel bank and the channel identity. Add the mean and peak of each feature over at most five consecutive complete observations, including the current one. A regularized logistic model ranks channels. A missing bank clears history. Hide channels at or below −63 dBFS and scores below −0.4 on the model’s logit scale. Display at most three. The scores are not probabilities that an event is occurring. No samples of the room audio are stored by this rule.

## Evaluation

Generate one new set of 100 mixtures with seeds 582010–582109. As before, use 20 rooms for each foreground count from one to five, and exactly 15 appearances of each class. The source files from the small corpus can recur across sets. This tests new combinations and positions within that corpus. It cannot establish performance on new recordings or human listeners.

Read seven QNX updates per room at the same block marks used in the first experiment. Replay the very same 700 updates through the original rule, the 3 dB rule and the frozen phone function. Clear memory between rooms. Missing banks get no guesses and count against recall. Match a proposal to the list of foreground labels anywhere in that room. No timing labels are available. A source active at another point in the clip still counts as a match. All missed and incorrect classes stay in the report.

The primary comparison is F0.5, weighting precision more heavily than recall. Use the learned shortcuts if they improve both precision and F0.5 over both level rules, retain at least the recall of the 3 dB rule, and produce at least one suggestion in half the polls. Otherwise use the 3 dB rule and keep this experiment visible. No retuning on the 100 new mixtures.

The live phone samples approximately every 700 ms and also clears out-of-date state on disconnect or a source change. The benchmark measures the ranking of the specified snapshots. It does not replay a particular browser’s rendering cadence.

## Recorded outcome

The [100 held-out mixtures](shortcut_inputs.json) produced [700 QNX readings](shortcut_frames.jsonl). Of those, 223 lacked at least one complete bank. All three rules stayed empty on those readings. [Full results](shortcuts.json) include each class and every learned decision.

| Rule | Correct / shown | Precision | Correct first choice / nonempty | Recall | F0.5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 568 / 1,423 | 39.9% | 261 / 477 | 27.0% | 0.364 |
| Within 3 dB | 420 / 920 | 45.7% | 261 / 477 | 20.0% | 0.363 |
| Learned | 515 / 880 | 58.5% | 309 / 437 | 24.5% | 0.458 |

The learned rule cleared the four comparison criteria. It now drives the phone. It proposed 490 fewer incorrect labels than the original rule and missed 53 more true labels across the same updates. Tapping a label only takes the listener to its fader. Manual access to all 20 faders remains available.
