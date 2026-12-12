# What gets through mute on someone else’s recordings?

The [500 generated events](../../docs/evidence/field/982451/alarm_route.json) have exact onsets, known alarm types and separate reference stems. They are useful for timing and level estimates. They tell us very little about sounds outside the generator. Freeze this second test before running any of its recordings through the detector.

## Independent source of labels

Use the evaluation split of [FSD50K](https://zenodo.org/records/4060432) by Eduardo Fonseca and colleagues. The [release](https://fsannotator.upf.edu/fsd/release/FSD50K/) has human labels for the whole clip. Some uploads are field recordings, some are generated and some have several overlapping sources. Keep surprising filenames, ambiguous labels, short events, quiet beginnings, synthetic sounds and misses. There are no verified onset annotations in this test. No result counts as an alarm recognition or false positive rate in a room.

Take all clips with the exact per-file [CC0](https://creativecommons.org/publicdomain/zero/1.0/) declaration and one of the following labels. Assign a multi-label file once, using the first matching row. These are counts from the metadata alone.

| FSD50K label | Files |
| --- | ---: |
| Siren | 34 |
| Vehicle_horn_and_car_horn_and_honking | 31 |
| Doorbell | 17 |
| Bicycle_bell | 30 |
| Microwave_oven | 40 |
| Dishes_and_pots_and_pans | 82 |
| Traffic_noise_and_roadway_noise | 54 |
| Total | 288 |

Use [the pinned mirror](https://huggingface.co/datasets/Fhrozen/FSD50k/tree/ccf1acaff12f3f4a4c10052dddafbb6d22152c9b). Check the complete label and clip metadata digests. Preserve the [selection](clips.json) before fetching audio. If a clip is missing, report the missing ID and keep it in the denominator. A clip may have appeared before in Earshot or in another training set. For example, we have used Freesound 371179 as a model example and 83465 in scene generation. The warning detector is rule-based. Make no claim of a novel holdout for a learned model.

## Signal path

1. Read each complete WAV, resample the mono channel from 44.1 to 16 kHz with SoXR HQ and peak-normalize to 8,192 integer units in signed 16-bit PCM. A completely silent file stays silent. Duplicate the signal into both ears. No loop, added noise, preclassification, cropping, speed change or per-example tuning.
2. For every file start the same [portable adapter](../../web/core.c) in a fresh state. Use no hearing correction, a −6 dBFS ceiling, both sliders muted and a timely zero speech estimate. The adapter advances the gain ramp with 260 blocks of silence before the recording. Feed 96 frames per step, pad the last block with zeros and add one block to flush the fixed 64-sample delay.
3. Run three conditions. The default plays the input at −12.04 dBFS peak with horn recognition off. The quiet copy multiplies the same input by 0.125 (−30.10 dBFS peak). The horn experiment uses the original level and enables horn recognition. Use every clip in every condition. Process offline in an AArch64 QNX 8 guest. This isolates the decision and mixing code from networking, scheduling, models and speakers. Repeat the class decisions on the same PCM with the released WebAssembly module and count every disagreement.
4. The primary measure is the number of Siren-labelled clips with at least one **siren code** while the input runs, including the last partial block and excluding the flush. Also count an open route of any kind in each group. For decisions outside the Siren group, a positive code is a response to a clip that can contain several sounds. Include the count of horn codes with and without the horn option. Report all three conditions, block counts and first response from file start. For files with an opening, report how much of the whole input’s energy falls inside the open blocks, and the gain of the output relative to the input over the whole file after alignment. Those are digital summaries. Neither separates an alarm from its background or establishes audibility.
5. Preserve results for all 288 files, the class sequence per file and the comparison code. Limit audio packaged with the site to eight examples chosen by their metadata before scoring. They are 58014 and 58015 (wail and yelp), 378257 (passing ambulance), 405590 (stairwell), 17124 (short horn), 2539 (doorbell), 137134 (microwave beeps) and 190031 (coins in a bowl). Report their output even if no control responds.

The [source dataset](https://arxiv.org/abs/2010.00475) is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This project extracts labels, groups overlapping events and links to the original creators. The audio subsets use per-clip CC0 declarations. This experiment is outside the original 18 checks. Never rely on this prototype to hear a warning.
