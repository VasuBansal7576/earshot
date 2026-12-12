# Does the same person stay in focus?

[Listen to the turn](../site/turn.html) · [Test protocol](TURNS.md) · [All decisions](../docs/evidence/field/turn_trials.jsonl) · [Aggregate scores](../docs/evidence/field/turns.json) · [QNX audio log](../docs/evidence/field/turn_qnx.json)

A listener starts out facing A, then looks toward B. Both read during the opening. In one ending A keeps speaking. In the other, a third reader takes A’s place. The program gets the stereo mixture and the time of the turn. The clean voices stay with the scorer.

We used 40 readers from LibriSpeech test-clean and four held-out sets of measured ear responses. Each reader is A once in each of four level combinations. That gives 160 conversations, each with two endings. A useful choice increases A’s SI-SNR relative to the room and favors A by at least 3 dB over B on the pre-mix signal test. A choice after A leaves always counts as a false match.

| Method | Useful / 160 | Chose but missed the criterion | Declined / 160 | Chose after A left / 160 |
| --- | ---: | ---: | ---: | ---: |
| Mixed opening and a Mac separator | 72 | 24 | 64 | 32 |
| Front-filtered opening and the same Mac separator | 122 | 9 | 29 | 2 |
| QNX filtering and speaker matching in both views | 104 | 0 | 56 | 2 |

**Direction mattered most in the opening.** Changing just the opening cue for the Mac separator added 50 useful choices and removed 30 false matches in the paired totals. The Mac method with the filtered cue had the most useful choices. The QNX version keeps both stages inside the guest and declines more often.

**Looking away has a cost.** The QNX matcher made a useful selection in 42 of 80 endings when A was 3 dB quieter than B after the turn, and 62 of 80 when A was louder. Its median improvement when it chose A was 10.30 dB. That number excludes all 56 refusals. The app leaves the room recording available when the matcher declines. It can still mistake a new speaker for A.

The listening page includes the first helpful match, refusal, false match and correct rejection by seed. No accepted present case fell short of the criterion. All examples use the recorded QNX output with the moderate profile, the original stereo warning input and the limiter. The reference track contains A alone and goes silent after A leaves.

## Timing and limits

The 320 native decisions agreed with the independent Python computation. The largest absolute cosine difference was 0.00000859. The median host request took 2.10 s and the 99th percentile took 3.38 s, including process startup and data transfer. These are whole-clip measurements. The six-millisecond output clock belongs to the separate mixer.

This is an offline experiment with two fixed views. A real head turn has motion, changing reflections and a microphone pair whose geometry can differ from the training data. No listener identified words in this test. It cannot establish a hearing benefit or safe use for a person.

Run `world/.venv/bin/python tests/turn_evidence.py` to recheck the decision rules and the public audio files without a guest. Regeneration with `make follow-study` needs a fresh evaluation directory, the licensed QNX setup and model inputs described in [BUILD](../BUILD.md).
