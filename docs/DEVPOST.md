# Earshot

**Turn down the room. Keep the conversation going when the AI stops.**

[Try the listening room](https://vasubansal7576.github.io/earshot/site/) · [Source](https://github.com/VasuBansal7576/earshot) · [Build and test](https://github.com/VasuBansal7576/earshot/blob/main/BUILD.md)

## Inspiration

Imagine asking someone in a noisy kitchen when help will arrive. You hear the person talking, but miss the two words that matter most. Turning up the volume also turns up the dishes.

I wanted to make speech easier to follow. Then I ran into a second question. If the software that brings out the voice crashes, what happens to the next word?

## What it does

Open the listening room and press **Play both**. How soon can they send for him? You'll hear the same sentence twice at matched loudness, first in the original mix, then through Earshot. The opening uses an illustration of moderate hearing loss. You can turn that off, compare fitting alone, and hear all 30 scored scenes.

What if the noise is another person? In **Voice focus**, listen for the word “tent” as two readers talk over each other. I gave Earshot a few seconds of one reader saying something different. Switch between the two voices. The Mac handles this experiment offline. QNX gets the selected voice and the original room.

Then play the café recording. I stopped the main AI process while sound was flowing through QNX. The smaller model took over for 15 audio blocks. At normal speed that is just 90 milliseconds. Slow the replay down to see exactly where it happened.

The intended first users are engineers evaluating hearing algorithms. A team can compare a new model with fitting alone, listen to the cases it makes worse, then check what reaches the output during a failure. With a running guest, the local version can process a recording from your own room.

## How I built it

I ran the University of Washington's Aurchestra speech separator inside QNX 8.0 on ARM64 using QEMU on my Mac. A phone browser controls 20 sound types and the hearing profile. The listening room lets anyone remix the 30 scenes from QNX recordings, take a blind preference test or inspect a crash on a four-CPU timeline. The Mac supplies simulated stereo scenes and collects the output.

The key decision was who gets to write the audio. The neural networks propose speech estimates. A higher-priority QNX process chooses a result every six milliseconds, falls back to the original mix when needed, applies fitting and limits digital peaks. An independent detector can restore the surroundings for alarm patterns. QNX messages, a resource manager, CPU runmasks and a security policy separate these jobs. The worker's write-open probe on the output failed as intended.

## What worked and what failed

I ran 100 minutes of speech through QNX, confirmed 1,000 worker kills and 1,000 pauses, and checked the returned audio against the guest clock. All one million source blocks came back in order. None were completely silent. The longest interval between outputs was 137.8 ms against a six-millisecond target. You can inspect every late interval and see which path carried the next sound.

A separate test boosted a candidate signal by 40 dB and the final digital peak stayed at −6 dBFS. Actual earphone volume depends on the hardware.

I used HASPI v2 to estimate speech intelligibility across 30 simulated scenes with one moderate hearing profile. Earshot averaged 0.627, compared with 0.537 for the original mix and 0.517 for fitting alone. Earshot beat the original in 24 scenes and lost in six. Compare **Kitchen 08** and **Kitchen 26** to hear why the average alone is insufficient.

I also tested six longer recordings across three hearing profiles. The average improved for each profile. One café example got worse. This is why I made it possible to hear the misses, open that exact room in the mixer, and see the scores alongside the source audio.

The voice experiment had a harder time in simulated rooms. With a sample, 130 of 200 trials improved target separation and 43 were declined. One in 200 requests for an absent reader was accepted.

The alarm detector missed my timing goal. One siren took 510 ms to flag against a goal of 50 ms. In a separate muted-output test, all 500 synthetic events triggered the detector, yet none kept full input level across the whole sound. Some beeps had already ended. The detector also raised false alerts. This research prototype cannot be relied on for warnings. The scores are estimates, and no human listening study or wearable validation has been conducted.

## What I learned and what comes next

A good average can hide the sentence the listener needed. I would start with the six regressions, test unseen rooms and speakers, and compare the predictions with listener judgments. A hardware prototype would also need calibrated output and a measurement of the full microphone-to-ear delay.

## Attribution and evidence

I used AI coding assistants and synthetic narration. UW supplied the trained Aurchestra models. The offline reader experiment uses SepFormer and WeSpeaker. My work connects it to QNX, assigns output ownership, handles deadline misses and process failures, and makes individual outcomes audible and inspectable.

[Full results](evidence/full/README.md) · [QNX codelab](CODELAB.md) · [Guest runtime](../qnx/REPORT.md) · [Security](../qnx/SECURE_STATUS.md) · [Per-block replay](evidence/handoff.csv) · [Scores](evidence/scores.csv) · [Limits](../LIMITS.md) · [Sources and licences](../CREDITS.md)
