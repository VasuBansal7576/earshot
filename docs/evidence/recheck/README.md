# What survived a fresh build?

**14 of 18 targets passed on the new build.** The [first scorecard](../field/RESULTS.md) passed 15. The extra miss came under CPU pressure. At high priority the QNX output task had zero blocked ticks in both tests, yet one input took over 12 ms to reach the output on the second run. Lowering the output priority for the control blocked 833 ticks and produced a five-second gap.

The two builds ran on the same Mac. Each had its own guests and recordings. A repeat on a second machine is still open.

[Compare all 18 checks](../../../site/endurance.html#rebuild) · [Second scorecard and queue measurements](summary.json) · [56 measurement files](measures.zip)

## What changed

The [qualification script](../../../qnx/qualification.sh) started with 363 source inputs and zero earlier measurements. It reused [120 verified downloads](../../../qnx/pinned_downloads.py) totaling 790,465,395 bytes. It rebuilt the model exports and applications, verified 106 runtime libraries, then prepared a QNX development guest and an appliance that starts the mixer at boot. Of the 123 installed files checked in each guest, 122 matched the first build byte for byte. Only the phone controller HTML changed. The executable code behind the measurements matched.

All 1,524 WAV files across the 206 room recipes matched the recorded input hashes. The new hearing comparisons used ten packets in flight instead of four, only for those prerecorded comparisons. [Here is why](../field/windows/README.md). The fresh build recorded three calibrations and 78 comparisons without a midstream hold or excluded take.

| Same test | First dedicated run | New build |
| --- | ---: | ---: |
| Moderate profile, mean HASPI for Earshot on 30 short scenes | 0.5979 | 0.5976 |
| Scored higher than the room / fitting alone | 20 / 23 | 20 / 23 |
| Improved in the 18 longer comparisons | 12 | 12 |
| Main model step, isolated 99th percentile | 2.658 ms | 2.306 ms |
| Main steps over 6 ms out of 100,000 | 60 | 34 |
| Launch to first nonzero return | 7.39 s | 8.44 s |
| Guest intervals over 12 ms | 239 | 205 |
| Longest guest interval | 54.83 ms | 25.72 ms |
| Restart windows with a long guest interval | 45 | 58 |
| Host return intervals over 12 ms | 661 | 616 |
| Longest host return interval | 82.99 ms | 161.11 ms |

The hearing estimates come from a model. The timing figures are observations from single trials. In particular, the shorter worst guest interval coincided with a longer worst wait at the Mac. The return path adds scheduling and transport delays.

## Four missed targets

* **5 · Worker loss.** All 1,000 terminations produced verified replacements. In 58 of the half-second restart windows at least one interval between completed outputs was longer than 12 ms.
* **11 · Priority.** The high-priority run had one late input under load. Its longest interval between completions was 13.78 ms. The input delay and the interval measure different things.
* **13 · Confinement.** Both workers were denied every tested operation. The three memory tests returned `EACCES`. The fixed criterion required `EPERM`. See [the policy and its boundaries](../../../qnx/SECURE_STATUS.md).
* **17 · Endurance.** All one million source blocks came back in order, with no all-zero blocks, during 1,000 kills and 1,000 pauses. The guest also held its previous input for 137 ticks. The 205 long output intervals fail the timing requirement.

For 202 of the 205 long guest intervals the trace also supplied the interval between successive triggers. All 202 trigger intervals already exceeded 12 ms. At the longest gap the triggers were 25.704 ms apart, and the next output finished 23.8 µs after its trigger. Three gaps lack that comparison. A faster final mix alone cannot account for the missing time.

In a replay of this host clock with regular 8 ms callbacks, the short adaptive queue ran empty eight times. Starting with 120 ms of recorded audio left one interruption. Starting with 480 or 720 ms avoided interruptions on this trace. Deeper queues add listening delay. This simulation cannot establish how a browser, Bluetooth headset or listener experienced the stream.

## Verify or repeat

From the repository root, after [setup](../../../BUILD.md), run the following.

```sh
world/.venv/bin/python tests/recheck.py --check
world/.venv/bin/python tests/held_input.py
```

The [checker](../../../tests/recheck.py) extracts only allowlisted data into a temporary tree, checks the interpreter sources against the run inventory, recomputes all 18 verdicts, replays the return clock and compares the result with `summary.json`. No program from the ZIP runs. The second command checks the earlier [interrupted capture](scoring-interruption.zip) and the completed run. `make audit` includes both.

For another build use [the fresh qualification instructions](../../../BUILD.md#fresh-qualification). A completed run with failed targets returns a nonzero exit status. The qualifying evidence names each missed target. An aborted run has no complete scorecard.

Three preceding attempts stopped before reaching a complete scorecard. A controller check addressed a forwarded port with the wrong HTTP host. The next run exhausted its recording attempts on kitchen audio, and also exposed a missing 90-second trim when rebuilding the ambience. The third reached the scoring step, where the reader still assumed four packets. The [capture logs and paired tests](../field/windows/README.md) preserve those distinctions. We left the original [acceptance evidence](../field/RESULTS.md) in place.
