# A voice can get through mute

[Listen to the readings](../../../site/recordings.html#books) · [Study plan](PROTOCOL.md) · [Every part](../../../docs/evidence/field/readers/parts.csv) · [Guest decisions](../../../docs/evidence/field/readers/decisions.gz)

**Earshot opened on 59 of 5,323 recordings by 28 of the 80 readers.** The default detector named a siren on 37 files. For one reading the openings covered more than half the input energy. These are warning responses on audiobook material. The recordings were not checked by a human for other sounds.

## Hear the difference

1. [Reader 121](../../../site/recordings.html?clip=10002833). Choose **All sliders muted**. The siren response began on the block ending at 0.804 seconds and lasted 336 blocks. Switch back to the original at the same point in the sentence.
2. [Reader 5105](../../../site/recordings.html?clip=10004131). There are two openings. The first got the four-beep label. The second remained unclassified. They cover 53.5% of the input energy, and over the whole recording the muted output measured 0.26 dB higher than the input.
3. [Reader 3081](../../../site/recordings.html?clip=10001123). The initial response became a siren without closing in between. That counts as one episode.
4. [Reader 1272](../../../site/recordings.html?clip=10000066). This opening was only nine blocks long, right at the end. [Reducing the input](../../../site/recordings.html?clip=10000066&test=quiet) removed it. This was the only recording for which the number of open blocks changed.

## Two complete clean splits

| Split and setting | Files opened | Readers | Episodes | Per hour | Open blocks | Input energy under those blocks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dev · default | 24 / 2,703 | 14 / 40 | 24 | 4.45 | 6,480 | 0.171% |
| Dev · one eighth level | 23 / 2,703 | 13 / 40 | 23 | 4.27 | 6,471 | 0.171% |
| Dev · horn enabled | 24 / 2,703 | 14 / 40 | 24 | 4.45 | 6,480 | 0.171% |
| Test · default | 35 / 2,620 | 14 / 40 | 36 | 6.66 | 10,092 | 0.267% |
| Test · one eighth level | 35 / 2,620 | 14 / 40 | 36 | 6.66 | 10,092 | 0.267% |
| Test · horn enabled | 35 / 2,620 | 14 / 40 | 36 | 6.66 | 10,092 | 0.267% |

The dev set had 5.39 hours and the test set 5.40 hours of original material. We copied each mono recording to both channels. The default and horn runs used a peak of 0.25. The horn option produced no horn labels. At the default level the dev set had 17 files with a siren response and eight unclassified. The test set had 20 with a siren response, three with a four-beep response and 13 unclassified. Files can have multiple responses.

The [generated hour](../../../docs/evidence/field/negative-982451.json) had one opening. Here we reset the detector for each recording and again halfway through the 15 longest files. Neither test estimates a listener’s daily experience. The [Café 78 experiment](../../../site/passing.html#opening) prompted this follow-up. It also shows why a missed warning and an unwanted opening both matter.

All 80 batches completed at the first attempt. QNX and the browser agreed on all 14,856 block labels in the four examples across three settings. The [summary](../../../docs/evidence/field/readers/summary.json) includes energy checks, file names and input hashes. Run `make readers-check` to repeat the audit. [LibriSpeech](https://www.openslr.org/12/) by Panayotov and colleagues, adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
