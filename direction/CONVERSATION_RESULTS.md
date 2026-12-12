# What happens when two filters listen to the same conversation?

[Listen to eight rooms](../site/front.html#conversation) · [Fixed protocol](CONVERSATION.md) · [850 scores](../docs/evidence/field/conversation.csv) · [All 680 takes](../docs/evidence/field/conversation_captures.jsonl) · [Summary](../docs/evidence/field/conversation.json)

The two-stage route had **no clear advantage over speech alone** in the planned comparison. In 57 rooms with competing voices, the average within-room change was −0.00032 HASPI. The paired 95% interval ran from −0.00882 to +0.00884. Twenty-three improved and 34 declined. Direction alone gave the highest average of the processed versions in this group. The original room scored higher still.

## Try the same moment

Open **Café 30**. Start quietly and play **Target** to learn the reader’s voice. Switch to **Speech**, **Front** and **Both**. The orange strip begins near 1.95 seconds. For the rest of this clip, the detector brings the original room back, including the interfering voices. **Kitchen 32** has no such opening. Use the menu for the biggest gain in Kitchen 146 and the biggest loss in Park 117.

The public player includes the first room in each recipe and the two extremes selected by the fixed rule. Every track uses the same 95,826 stereo samples of scene time, just under six seconds. We remove 174 samples from the start of each QNX return and trim the other tracks to the same length. One constant per version matches its stereo RMS to the lowest required target for that comparison, at most 0.06 with peaks below 0.491. The 24-bit FLACs use no added hearing-loss simulation. [All gains and source hashes](../site/listen/conversation.json) are public.

The [timeline check](../web/conversation_trace.py) reads the exact [32 compressed guest traces](../docs/evidence/field/conversation_traces.zip) for the player, verifies the hashes from the capture records and compares every complete block peak to the decoded audio after reversing the playback gain. It excludes repeated input ticks from the file clock. The 6 ms decisions are aligned with the trimmed audio. The first and last samples of a change can include a short crossfade.

## All 170 remaining scenes

The values are mean HASPI scores for one simulated moderate profile, on a scale from 0 to 1. The intelligibility model compares a processed signal with the intended reader's dry reference. These scores use the original levels. They do not measure a listener’s comprehension.

| Room | Scenes | Original | Fit only | Speech | Front | Both | Both above speech |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Café | 29 | 0.2703 | 0.1844 | 0.2544 | 0.2716 | 0.2574 | 12 |
| Conversation | 28 | 0.2782 | 0.1964 | 0.2487 | 0.2587 | 0.2449 | 11 |
| Street | 29 | 0.4511 | 0.3640 | 0.4487 | 0.4390 | 0.4268 | 7 |
| Kitchen | 28 | 0.6562 | 0.6585 | 0.8129 | 0.8914 | 0.8905 | 22 |
| Park | 28 | 0.8118 | 0.8093 | 0.9254 | 0.9181 | 0.9074 | 10 |
| Home | 28 | 0.7231 | 0.6791 | 0.7145 | 0.6921 | 0.7177 | 17 |
| All | 170 | 0.5298 | 0.4795 | 0.5649 | 0.5758 | 0.5714 | 79 |

The overall mean change from speech to both filters was +0.00651, with a paired interval of −0.00377 to +0.01939. The largest increase was +0.62128. The largest decrease was −0.13323. More cases declined than improved. Whole-scene resampling preserves the pairing but cannot make the underlying voices, backgrounds or spatial responses independent. Keep the [earlier 30 examples](../docs/evidence/field/scores.csv) separate.

All 57 café and conversation scenes include a generated siren. The detector was active in **83,728 of 114,000 blocks** across the two compared routes. This changes what the listener can hear. A [separate follow-up](WITHOUT_SIREN.md) removes only the recorded siren stem and keeps the detector active.

## Cost and failure modes

* Preparing both estimates for six seconds of stereo took a median 2.16 seconds including transfer. The 99th percentile was 2.84 seconds. The comparison uses stored material and does not run on live microphone input.
* The 680 completed sessions contained three repeated ticks, 162 guest output intervals over 12 ms and zero completely silent source blocks. We kept every fallback. One interrupted fitting attempt on the first café ended while the guest was still closing the stream. The capture now waits up to two seconds for the guest to finish that transition.
* In the [180 separate directional tests](../docs/evidence/field/conversation_angle.jsonl), the head-on target gained 7.22 dB SI-SNR with direction alone and 6.41 dB with both stages. For off-axis speech, both stages lost 15.16 dB on average, worse than the original in all 30 rooms. Even speech by itself can be distorted. This option stays off by default.

## Reproduce it

Run `make audit` to reconstruct the published comparisons and check the listening files without QNX. For an independent remeasurement, use a prepared development checkout with the pinned scene files and an idle guest. Use a fresh output directory by starting from a clean checkout. The recorder keeps existing complete takes and logs incomplete attempts. The commands below keep new measurements under `direction/out/conversation`. Publish only into a separate copy with empty destinations to preserve the earlier evidence.

```sh
make evaluation-inputs conversation-guest
bash direction/conversation/build.sh host
models/.venv/bin/python direction/scenes.py challenge
world/.venv/bin/python direction/conversation/measure.py angle
world/.venv/bin/python direction/conversation/measure.py capture
hearing/.venv/bin/python direction/conversation/score_clips.py --workers 2
```

The [numerical exporter](conversation/results.py), [player exporter](../web/conversation.py) and [timeline exporter](../web/conversation_trace.py) each accept `--publish`. They preserve existing records and refuse conflicting content. The 24-question [listening exercise](../site/session.html) uses some of the same takes under a different, simulated hearing condition.
