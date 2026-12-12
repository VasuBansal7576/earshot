# Keeping prerecorded comparisons aligned

A fresh build stopped when the kitchen recording at the moderate setting had one repeated input on each of three consecutive attempts. Across all rooms there were seven recordings with midstream holds in 47 attempts. Those attempts remain outside the scores.

We kept that exact input and the original kitchen benchmark distinct. Follow the [test order and decision rule](../../../READ_AHEAD.md) for each set of eight 30-second QNX recordings.

| Kitchen input | Takes with midstream holds using four packets | Using ten packets |
| --- | ---: | ---: |
| Original benchmark | 0 of 4 | 0 of 4 |
| Interrupted build | 2 of 4 | 0 of 4 |

The three earlier failures were unpaired. The second row cannot change the decision from the first. The first row alone shows no improvement. The longer queue increased typical packet round trips from about 24 to 60 ms. The next rebuild uses ten for the prerecorded profile captures only. Live sound and the endurance clock retain their own settings.

The file hashes diverged because the fresh decoder missed a 90-second limit before selecting a segment. The corrected generator reproduced all 206 rooms and all 1,524 WAV files, including the dry speech and separate background sources. The build now checks them before guest testing.

Run `world/.venv/bin/python qnx/window_results.py --check` to verify sequence timing and summary totals. `clocks.json.gz` contains relative packet timings and input positions. `summary.json` separates final holds, waits over 12 ms on each clock and per-take medians. Re-create the rooms locally with `world/.venv/bin/python tests/room_inputs.py --regenerate` after setup.
