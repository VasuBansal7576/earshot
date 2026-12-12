# Speech in front

A café has two kinds of interference. A plate clatters. A second person speaks. A speech model can keep both people. A spatial filter can keep the plate in front of you. Can the listener get the benefits of both?

The [first thirty recordings](../docs/evidence/field/scores.csv) helped motivate this test. All five kitchens scored higher with the standard speech route than with the untreated recording. Four of five conversations with a friend scored lower. Those scenes are development examples. This document fixes the question, algorithm, comparisons and reporting rules before measuring the combined route.

## Method for recordings

1. Run the existing [4,027-parameter front filter](front.c) at 16 kHz. Retain 7/8 of its mono estimate and 1/8 of each original channel. This fixed mixture keeps a little difference between the ears for the next stage. Align the channels by removing the front filter's 64-frame delay, flushing with one zero block.
2. Pass the result to UW Aurchestra's large speech model with the existing [level controller](../models/agc.h) and QNX ONNX Runtime engine. Keep the model's 64-frame delay for the guest mixer. Zero the initial 64 positions before sending any candidate. This uses the entire recording before playback. No microphone mode.
3. Send the unaltered stereo room **and** the aligned candidate to the guest's existing auxiliary input. Only an eligible main-model block permits the candidate. Keep the backup, raw fallback, independent stereo alert monitor, fitting and limiter. No algorithm gets the target reference.

## Tests

Use the [existing scene recipes](../docs/evidence/field/scenes.csv) numbered **0030 to 0199**, all 170. These recordings were used in our separation study. Their speech and background sources may overlap the development material. They have no prior HASPI score in our original paired test. This is an extension on synthetic rooms, not a blind challenge or a listener study.

* Use the moderate profile and café mix for every guest recording, including the street scene. Those settings match the earlier 30 short examples. Use the same original audio, reset state and use the same source window for each version. Rotate the order of the four conditions by scene index. Include every fallback, warning and held tick. Use the first complete capture. Preserve any interrupted attempt and its reason.
* Compare fitting alone with both model workers paused, the standard speech model, direction alone and the two stages above. Also score the untouched room with the same moderate audiogram. Retain the previous 30 results separately.
* Use HASPI v2, better ear, the CEC2 calibration and seed used in [the existing scorer](../hearing/score_field.py). Use the original dry speaker and a common 95,826-frame interval. Drop 174 frames at the start of each processed return and the end of the source and reference. No loudness matching for scoring.
* The primary comparison is the mean change from standard speech to speech in front **within the café and conversation recipes combined**. They have competing talkers. Report the result even if negative. Also show all six groups, total counts, ties, losses and worst scene against the standard route. Give paired percentile intervals from 10,000 whole-scene resamples, seed 0. These intervals describe these scenes. They do not account for dependence from reused speakers, backgrounds and ears.
* Check the new code on the [180 directional trials](PROTOCOL.md), using the existing target, reference interval and SI-SNR calculation before the mixer. Include every wrong-direction trial, a particular risk. Do not count these as 180 additional independent listeners. Report the cost of preparing the estimate separately from six-millisecond playback.

Use the first scene by number of each recipe for listening, plus the largest improvement and largest loss relative to standard speech. Label the latter two as extremes. Use the same listening interval and document any level adjustment. Preserve all numerical results, including if the option turns out to be of limited use. This experiment cannot change any of the original 18 acceptance checks.
