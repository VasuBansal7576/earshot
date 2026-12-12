# What does the replacement remember?

[Compare the recordings blind](../site/return.html) · [Fixed study plan](PROTOCOL.md) · [All scores and timing](../docs/evidence/field/recovery/summary.json) · [Block differences](../site/listen/return.json)

**Restoring the speech model’s recent state reduced the typical loss from a restart.** Across twelve readers in a simulated kitchen, the paired improvement was **2.62 dB** in the first comparison and **2.69 dB** in the second. It took the replacement about three extra blocks on the backup to get there. The [ordinary guest](../qnx/src/ai.c) still starts fresh.

## Hear three examples

* [Reader 2094, quiet voice, first test](../site/return.html?take=r14-soft-200&test=1). The main model stopped near 1.2 seconds. Starting from scratch cost 11.28 dB against its uninterrupted recording. Restoring state cost 0.25 dB. After the first returning block every later sample in that recovery take matched its uninterrupted counterpart.
* [Reader 672, first test](../site/return.html?take=r03-even-400&test=1). The comparison went the other way by 1.73 dB. The recovery take also had six raw blocks starting at 0.66 seconds, well before the requested restart at 2.4 seconds. In the [second test](../site/return.html?take=r03-even-400&test=2) the comparison favored recovery by 1.82 dB.
* [Reader 2094, quiet voice, second test](../site/return.html?take=r14-soft-600&test=2). Recovery lost **12.13 dB** against its own uninterrupted control, the largest loss in any take. Six raw blocks began near 1.19 seconds. The planned restart was at 3.6 seconds. **60.4%** of the squared difference between the two tracks occurred before that restart. An unusually poor uninterrupted control also made a fresh start look good on this sentence.

Use **Restart** and **No restart** for each version. Select A, B or **Hard to tell** to reveal them. **Largest difference** goes to just before the six milliseconds where the recordings diverge most. Playback levels are matched. Use the original files below for signal analysis.

## Four boots in order

We restarted the main worker once in 21 of the 36 takes per boot. We retained the first complete recording every time. There were no incomplete runs. The extra twelve readers each have one restart and one control in each boot. Reader 2094 has three voice levels and three restart points per level. Those nine restarts do not enter the twelve-reader medians.

| Boot | Main worker | Median change against steady, 12 readers | Median blocks on backup | Median return | Longest return | Intervals over 12 ms | Longest late interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [1](../docs/evidence/field/recovery/boot-1.zip) | Fresh | −2.81 dB | 18 | 113.55 ms | 119.69 ms | 3 | 16.50 ms |
| [2](../docs/evidence/field/recovery/boot-2.zip) | Restore | −0.12 dB | 21 | 131.64 ms | 137.57 ms | 3 | 17.51 ms |
| [3](../docs/evidence/field/recovery/boot-3.zip) | Restore | −0.08 dB | 21 | 136.67 ms | 138.49 ms | 2 | 12.60 ms |
| [4](../docs/evidence/field/recovery/boot-4.zip) | Fresh | −2.86 dB | 18 | 113.46 ms | 166.70 ms | 6 | 17.44 ms |

**How to compare.** For each reader subtract the uninterrupted SI-SNR from the restarted SI-SNR on that boot. Then subtract the fresh-start difference from the recovery difference. Take the median of those twelve values. The [two comparisons](../site/return.html#comparison) were boot 2 against 1 and boot 3 against 4. Eleven and twelve readers improved respectively. Reader 4507 gained most in both pairs, 7.06 and 7.07 dB. All twelve readings use the same kitchen bed. A larger score means a better waveform match to the original voice. No person has scored the words.

All 84 requests replaced the intended process. The signal landed within 5.74 ms of the chosen point in the audio. The table gives the longer time from signal to return. All 42 restoration attempts worked and replayed 20–22 missed steps in 38.65–43.69 ms inside the worker. The backup alone covered the handoffs. Across all 144,000 delivered blocks there were no all-zero blocks, held inputs or warning overrides. The highest digital sample magnitude was 0.501188 or lower. All 14 late intervals count even though the files play back on a regular clock. Both pairs passed the [threshold for further listening](PROTOCOL.md#interpretation).

## Where did the difference occur?

This follow-up calculation uses all 84 restarted tracks and their matched controls. For each unscaled stereo recording we summed the squared sample differences within each block. We counted the first block back with the transition because it includes a crossfade. The [index builder](player.py) retains the result for every comparison, including changes before the requested restart.

* After the first block back, every sample matched the uninterrupted control in **20 of the 42** recovery takes and **none of the 42** fresh starts.
* More than half the difference occurred after that block in **9 of 42** recovery takes and **37 of 42** fresh starts.
* The closest SI-SNR match in all 84 takes was the louder example at 3.6 seconds on boot 2, 0.004 dB below steady. The largest absolute difference was the 12.13 dB loss above.

Any interruption earlier in the sentence can change the model’s later estimates. The measurements cannot isolate a single cause for each difference. The [worker](../qnx/src/ai.c) restarts its speech history when it misses a sequence, even if the process survives. Restoring a checkpoint after a kill cannot repair earlier missing history.

## Check or extract

Run `make recovery-check` after [setup](../BUILD.md#recover-the-current-sentence). Each ZIP stores the 15 uninterrupted stereo files as little-endian float32, 21 bytewise differences against the matched file using XOR, and `run.json` with the process and block records. The following example reconstructs one exact take in memory from the repository root.

```python
from pathlib import Path
import hashlib, sys
import numpy as np

sys.path.insert(0, "recovery")
from evidence import unpack

meta, files = unpack(Path("docs/evidence/field/recovery/boot-2.zip").read_bytes())
key = "r14-soft-200"
assert hashlib.sha256(files[key]).hexdigest() == meta["takes"][key]["output"]
audio = np.frombuffer(files[key], dtype="<f4").reshape(96000, 2)
```

The archives contain public recordings and derived data. The in-memory model state stayed in disposable QNX guests. It could contain information about a voice. The experiment never used personal recordings or microphones. It used the optional Arm engine, 10-packet transport and one Apple Silicon Mac. These results do not change the original [acceptance results](../docs/evidence/field/RESULTS.md). See [credits](../CREDITS.md).
