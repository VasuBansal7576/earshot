# Choose the word that loses the main model

An 8.4 second sentence contains 1,400 six-millisecond blocks. It is easy to pick a single word that worked. Can someone else pick the moment and get a new, inspectable recording?

In a prepared [development checkout](../BUILD.md), leave the guest idle, close the listening server, start the dedicated compiler VM with `bash infra/start_colima.sh` and try

```sh
make word WORD=tempest
```

This requests **one real restart of the main inference worker**. It sets the café mix, no hearing profile and individual tracks off. It uses a fixed LibriSpeech scene and no microphone or automatic playback. A new local folder under `bridge/out` holds the samples, scheduler trace and a standalone HTML replay. The worker is supervised by QPLMS. Leave other applications and guests alone. Stop the compiler VM when done with it.

## Eight choices fixed before acquisition

Use the words **ceased**, **advance**, **leave**, **sail**, **loose**, **shock**, **tempest** and **capsize**, in that order, with one fresh guest session per word. These are long enough to place a trigger with some margin and leave time for the worker to return. Preserve failed attempts. Use each first complete capture, including missed targets, output delays, held inputs, releases that used the original room and incidental model misses outside the restart.

The [transcript](../web/crash_demo.py) has approximate word boundaries. A host command starts a kernel capture shortly before the requested midpoint. The capture and fault command take time to arrive. Interpolate between the output completion times bracketing the **actual** request to estimate its place in the file. Print both the chosen word and the measured position, even if it landed elsewhere. The request and the first use of the backup are distinct. Report the observed gap between the request and kernel thread death using the same clock conversion as [the lesson](../qnx/lesson.py).

The recording preserves returned samples back to back. It is possible for every block to be present and for playback to have been delayed. Count intervals over 12 ms on the guest including held ticks. Compare that with the interval between adjacent distinct source completions. Neither measures earbud latency. Results are demonstrations on a single sentence and configuration. The [million-block tests](evidence/field/RESULTS.md) remain the tests for the original numerical targets.
