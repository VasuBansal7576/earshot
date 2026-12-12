# What happens after the backup stops?

[Try the kitchen](../../site/kitchen.html) · [Plan](PROTOCOL.md) · [All 36 runs](../../docs/evidence/field/kitchen/summary.json) · [Additional recordings and logs](../../docs/evidence/field/kitchen/comparison.zip)

**QNX returned audio through every restart. The recovered mix still changed.** For all twelve additional readers, the speech estimate with a restart was closer to the original voice than the kitchen mix was. Every restarted mix scored lower than its uninterrupted control. The median paired cost was **3.34 dB**.

These are digital measurements from 36 six-second runs on a QNX 8 development guest on one Mac. We mixed existing recordings with the same dishes, music and second talker each time. No personal recording, listening participant, earbud or physical microphone was involved.

## Try an example

Select **Quieter** and **No restart**. Listen through the sentence with **Earshot** selected. Now switch to **Around 1.2 s**. In this condition QNX processed 23 fresh blocks on the backup before the first main estimate returned. The full six-second result actually scored *below* the unprocessed room. Try the later restart around 3.6 seconds too. It beat its uninterrupted control on the same measure.

| Example voice relative to the kitchen | No restart | 1.2 s | 2.4 s | 3.6 s |
| --- | ---: | ---: | ---: | ---: |
| −6 dB | +9.87 | −1.39 | +3.55 | +11.02 |
| Equal RMS | +9.77 | +1.75 | +5.49 | +9.46 |
| +6 dB | +6.44 | +5.81 | +5.99 | +6.34 |

Every entry is the change in SI-SNR in dB from the corresponding room. It measures agreement with a supplied waveform after allowing a fixed change in scale. Neither this metric nor a nonzero output means someone could understand the words. There was one run per cell.

## Twelve other readers, one question

We mixed twelve more voices at equal RMS and aimed at 2.4 seconds. Here the median improvement over the room was **9.42 dB** without a restart and **4.72 dB** with one. The paired cost comes from taking the difference for *each reader first*, then the median. Costs ranged from 1.45 dB to 7.46 dB. The twelve readers account for 24 runs. The twelve examples above use one other reader and are kept separate.

## Did the change end when the main model came back?

The [planned comparison](PROTOCOL.md) scores the whole phrase. After seeing the early losses we also asked where the two outputs differed. For each restarted take we subtracted the uninterrupted stereo output at the same input block, before any playback gain changes. We summed squared differences across both channels and divided by the corresponding sum over the full sentence.

* In **18 of 21** pairs more than half of that difference occurred **after** the first returning main block. The median share was **95.4%**. The quieter example at 1.2 seconds had 98.1% there.
* The later region is usually much longer. We also compared two equally long windows. The first starts with the first backup block and includes the first main block, which can contain a transition. The second starts immediately after it. In **13 of 21** pairs the second had the higher RMS difference.
* Other late estimates can lead to different choices even before the signal. In one pair the earlier region accounted for 84.7% of the difference. The worker starts with fresh [model and gain state](../../qnx/src/ai.c). These data alone cannot separate the effects of losing that state from the timing of the other processing.

The [21-row table](../../docs/evidence/field/kitchen/after.csv) includes the two endpoints as zero-based block numbers, energy shares, RMS differences and counts outside the transition. The [calculation](after.py) is a follow-up description. It is neither a listening score nor part of the original targets.

## Check the signal

All 21 actions replaced the requested worker. Their interpolated positions were 4.06–5.48 ms early, within the planned 60 ms window. The backup covered 21–23 new blocks (126–138 ms of source material) near each restart. None used raw audio during that interval. Every run includes the initial warmup, when the room itself may play. No warning override, held tick or all-zero block occurred. **Eight** intervals between output completions exceeded 12 ms, with a maximum of **23.132 ms**. Playback of a saved file omits those waits.

Chrome rejected a driver-generated page before any audio was sent on the first attempt. We kept its receipt and [served the same test page from the local application](study.py). Chrome’s network protections stayed on. The [archive](../../docs/evidence/field/kitchen/comparison.zip) includes the interruption hashes in `run.json` along with the run identities. Each of the 36 slots uses its first complete return.

Run `make kitchen-check` after [setup](../../BUILD.md). It checks the mixture, peaks, source order, control messages, timing, output samples, scores and comparison. Repeating the measurements requires a separate checkout, the original public audio and a prepared development guest. See [the recording plan](PROTOCOL.md) before `make kitchen-study`.
