# Eight words, eight restarts

[Pick a word](../site/trace.html#choose-word) · [Experiment plan](WORDS.md) · [Measurements](evidence/field/word-choice.json)

Could the demonstration work if someone else chose when to stop the model? We fixed eight possible words in advance and streamed the same sentence to QNX eight times. Each time we asked QNX to kill the main speech worker once. Each recording comes with its own process IDs, kernel events, decision log and stereo return.

All eight requests fell inside the selected word’s estimated boundaries, 9 to 28 ms before the intended midpoint. In every run the backup supplied 22 source blocks, or 132 ms of sound. Every one of the 11,200 source blocks came back and none was all zeros.

| Open a recording | First backup block | Main returned at block | Request to first main output, ms | Longest guest interval, ms |
| --- | ---: | ---: | ---: | ---: |
| [ceased](../site/listen/words/ceased.html) | 242 | 264 | 141.85 | 6.10 |
| [advance](../site/listen/words/advance.html) | 338 | 360 | 140.85 | 8.00 |
| [leave](../site/listen/words/leave.html) | 578 | 600 | 137.69 | 6.24 |
| [sail](../site/listen/words/sail.html) | 672 | 694 | 140.82 | 9.54 |
| [loose](../site/listen/words/loose.html) | 722 | 744 | 138.81 | 10.20 |
| [shock](../site/listen/words/shock.html) | 968 | 990 | 138.62 | 11.00 |
| [tempest](../site/listen/words/tempest.html) | 1096 | 1118 | 147.86 | **15.08** |
| [capsize](../site/listen/words/capsize.html) | 1239 | 1261 | 140.05 | 6.69 |

The guest missed the 12 ms limit once, in “tempest.” The “sail” and “shock” sessions each held the input for one extra tick. The guest interval column includes those ticks. The audio file joins the source blocks in order. It can sound continuous despite a late guest return.

The [original “sail” exercise](CODELAB.md) and the film use a ninth, earlier recording with a different trace. In that recording the backup supplied 24 blocks. Neither count measures acoustic delay or proves an inaudible transition.

## Check a recording

Open any word offline in a recent browser. Try **Play sentence**, select any word in the transcript, then use the slider and arrow keys to step through the backup blocks. Switch to the kernel view for the process timeline. The page decodes and checks the packaged records locally. Open the download section to save the stereo WAV, per-block CSV and trace event JSON. Keep the [published measurements](evidence/field/word-choice.json) as an independent reference when comparing a copy.

With the [listener setup](../BUILD.md#listen-without-a-guest), run the check from the repository root.

```sh
world/.venv/bin/python web/word/card.py --check
world/.venv/bin/python tests/browser.py --only words
```

The check recomputes the timing from each guest log, verifies the original audio and kernel record identities and compares each page to a fresh render. The browser test disables networking, steps through every selection and checks downloads against the recorded data. To acquire a new take on a prepared guest, see the [experiment plan](WORDS.md).
