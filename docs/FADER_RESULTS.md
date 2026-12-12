# What changed when we moved one slider?

[Try the controls](../site/live.html#tracks) · [Inspect the 20 rows](../site/results.html#faders) · [Test plan](FADERS.md) · [Per-mixture measurements](evidence/field/faders.jsonl) · [Summary](evidence/field/faders.json)

The phone sets a gain on a model estimate. A real dish, bird or voice can also appear in other estimates and in the stereo remainder. The gain you request and the change to the sound you hear can differ.

We tested the live bank in QNX on 100 mixtures. Each had one to five foreground labels. A selected sound played in three separate guest sessions with just that gain changed. We compared the returned stereo mean with both the known target and the remainder of the original input. The table uses the change in each fitted coefficient relative to the measured 0 dB setting. No fitted coefficient was negative.

| Request | Median target change | Moved as requested | Within 2 dB of request | Median change to other sounds, either way |
| --- | ---: | ---: | ---: | ---: |
| −6 dB | −2.44 dB | 96/100 | 20/100 | 0.14 dB |
| +6 dB | +3.35 dB | 98/100 | 34/100 | 0.26 dB |

The largest change to the remainder was 4.06 dB. The medians conceal large differences between sounds. For a +6 dB request, crickets moved +5.99 dB, speech +4.30 dB and hammering +1.33 dB at their respective medians. The median car horn barely moved. The independent warning route opened during three of its five mixtures. Two other horn mixtures had no override. This experiment cannot isolate one cause of a weak response.

## What the listener can do

In [Live](../site/live.html), enable **Mix individual sounds** and select **Show measured slider effects** to see both medians for each control. An estimate from five mixtures is a reason to check by ear. It is too little information to predict the effect on another recording. [Studio](../site/studio.html) uses a different, more expensive separation model. Its controls do not inherit these numbers.

## Which outputs counted

All 300 recordings completed on the first attempt. Of 249,900 source blocks, 248,045 used the main model, 348 used the backup and 1,507 used room audio. There were also ten extra held ticks, no entirely silent returned blocks and 69 intervals above 12 ms. The detector opened the independent stereo path on 28,146 source blocks, including times with another foreground sound present. The label of the selected control does not say what triggered an opening. The analysis keeps the effects of the limiter, warning route and model misses.

The [public checker](../qnx/fader_scores.py) uses the archived inner products to solve the two-coefficient fit, verifies the gain vector and session order for every take and recomputes these counts without redistributing the source corpus. Raw local captures are needed to extract the inner products again. [Negative controls](../tests/fader_rejections.py) change the gain, reference order, trace identity and moments to exercise rejection.

```sh
world/.venv/bin/python qnx/fader_scores.py --check
world/.venv/bin/python tests/fader_rejections.py
```
