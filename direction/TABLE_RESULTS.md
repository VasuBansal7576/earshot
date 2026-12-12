# What changes when you turn?

[Try three seats](../site/table.html) · [Method fixed before capture](TABLE.md) · [Summary](../docs/evidence/field/table/summary.json) · [Input, timing and output records](../docs/evidence/field/table/receipts.json)

The target voice was easier for the filter to separate **only when the listener faced that reader** in this test. Facing the wrong seat made the match worse in all 36 other views. You can hear that cost by changing seats in the middle of a word. Press **Everyone** to hear the room at the selected angle.

We compared the target alone with the room and then with the QNX output. Each cell gives the range of changes in SI-SNR in decibels. Higher means the estimate matched the target more closely. The level of the target is relative to each other reader before simulating the ears.

| Target voice | Facing the target, six views | Facing another seat, twelve views |
| --- | ---: | ---: |
| 6 dB quieter | +6.31 to +11.87 | −19.97 to −3.10 |
| Same level | +5.63 to +9.73 | −30.42 to −7.92 |
| 6 dB louder | +3.91 to +5.65 | −43.09 to −14.39 |

These are 18 arrangements of **the same three recordings**. The room uses one set of measured ear responses, fixed directions and no echoes, background noise or head tracking. Nobody took a listening test. A [larger test of 180 rooms](../site/front.html#collection) shows how the filter can lose the intended voice when conditions change.

## Did the browser reproduce the guest?

Across 5,184,000 samples the largest absolute difference between the browser and QNX versions was below 0.000000030. The combined signal-to-error ratio was 145.51 dB. The stored examples restore the original QNX samples using compressed differences from the browser output. A personal recording starts in the browser. A separate local action can send the three mixtures to QNX for comparison.

QNX processed 54,000 six-millisecond blocks. The measured median was 105 µs, the 99th percentile was 194 µs and the largest observation was 10.18 ms. This is an isolated file filter. The measurement excludes streaming, hearing profiles, warning detection and device playback.

Run `make table-check` to reconstruct the rooms and results locally. `make table-study` captures a new run with the prepared development guest and refuses to replace an existing result.
