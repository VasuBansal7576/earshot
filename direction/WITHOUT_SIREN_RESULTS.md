# What changed without the siren?

[Listen and compare](../site/passing.html) · [Study plan](WITHOUT_SIREN.md) · [57 paired results](../docs/evidence/field/without-siren/paired.csv) · [All 285 new scores](../docs/evidence/field/without-siren/scores.csv)

**Direction followed by speech separation produced no clear average gain over speech separation alone.** With the siren removed, the combined route scored higher in 30 conversations and lower in 27. Within the same study, recording 197 gained 0.15034 and recording 167 lost 0.15603. Both examples are in the player.

We reused the 29 café and 28 conversation scenes from the [170-room study](CONVERSATION_RESULTS.md). We subtracted one known generated siren at its recorded gain and processed all 57 new mixtures on the development guest. The warning monitor stayed active. A higher HASPI score means the model predicted better intelligibility with the specified moderate profile. No human listener took this test.

## How much did the choice of filter matter?

Each difference below compares a route with the regular speech estimate on the same signal. The paired change subtracts its difference with a siren from its difference without one. Intervals are 95% percentile estimates from 10,000 whole-scene resamples. These are exploratory comparisons on reused scenes, without corrections for multiple comparisons.

| Route relative to speech alone | Higher / lower | Mean difference | Interval |
| --- | ---: | ---: | ---: |
| Combined, with siren | 23 / 34 | −0.00032 | −0.00882 to +0.00884 |
| Combined, without siren | 30 / 27 | −0.00015 | −0.01463 to +0.01422 |
| Paired change for combined | 31 / 26 | +0.00017 | −0.01519 to +0.01570 |
| Direction alone, with siren | 32 / 25 | +0.01361 | +0.00068 to +0.02755 |
| Direction alone, without siren | 21 / 36 | −0.01178 | −0.03092 to +0.00685 |
| Paired change for direction alone | 26 / 31 | −0.02540 | −0.04679 to −0.00392 |

For all three routes, QNX restored the room on 41,864 of 57,000 blocks with the siren and 340 of 57,000 without it. The mean score for speech alone rose from 0.252 to 0.841. Removing the siren changed both the input to the model and how often the warning detector overrode it. These data cannot separate their effects. Earshot keeps direction optional.

## Which sound caused the remaining response?

In [Café 78](../site/passing.html#opening), the detector labelled a siren at 0.636 seconds. In the original recording the added siren did not begin until 1.670 seconds. Even after subtracting it, all four QNX passes opened from source block 106 through 445 inclusive. The 340 active blocks represent 2.04 seconds, including time the decision stayed active after detection.

We then tested [every combination](OPENINGS.md) of the three voices, café chatter, dishes and music. **The first voice by itself reproduced the response.** Every one of the 32 combinations that contained it triggered the siren label. None of the 32 without it did. Summing the selected sources and subtracting the omitted ones produced the same decisions for every block. The browser detector on the full mixture matched all 4,000 fresh-input decisions in the guest logs. This result identifies a source in this simulated room. It says little about the frequency of such mistakes elsewhere. The [audiobook experiment](../world/recordings/readers/PROTOCOL.md) asks a separate question about the original recordings.

## Audit the recordings

All 228 first-complete runs are included. There were no incomplete attempts, held ticks, missing detector decisions or entirely silent returns. **41 intervals between guest outputs exceeded 12 ms.** The longest was 23.343 ms. Each pair in the player uses its own real scheduling outcome. Recordings play in sequence and omit transport waits.

* [Capture ledger](../docs/evidence/field/without-siren/captures.jsonl), [timing and recipe summaries](../docs/evidence/field/without-siren/summary.json) and [32 complete traces for the playable pairs](../docs/evidence/field/without-siren/traces.zip).
* [40 matched tracks and gains](../site/listen/passing.json) and [the exporter](../web/passing.py). The choices were fixed in advance by rule. The player includes the first room from each recipe and the two extremes observed without a siren.
* [All 128 renders](../site/listen/openings.json), [four QNX logs](../docs/evidence/field/without-siren/openings.zip) and [source reconstruction](../web/openings.py). The browser explicitly reruns the detector when the selected sources change.

After [setup](../BUILD.md), run `make passing-check` from the project root. The check verifies the stored scores, captures and relationships between conditions. Recomputing HASPI from new QNX audio requires `make passing-study` in a separate evaluation checkout.
