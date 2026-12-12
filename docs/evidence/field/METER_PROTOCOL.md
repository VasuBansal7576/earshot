# Which sounds belong on the phone?

The phone offers up to three shortcuts to the strongest of 20 faders. A separate QNX process handles warning sounds. These shortcuts have no authority over that process.

## Before measuring

Use the checkpoint authors’ small test corpus and the same four banks and speech specialist as the live mixer. Generate 200 new mixtures with seeds 481250 through 481449. Randomize positions with CIPIC room responses. Each half has 20 scenes at each foreground count from one through five. Each class occurs in 15 of the 100 mixtures. Use one level adjustment per mixture, shared by the stereo pair and every reference. Keep the source identities and audio hashes.

These are new mixture recipes. The small corpus reuses the same recordings in both halves. Results cannot establish generalization to a new room, speaker or sound source.

## On the device

Stream each 833-block excerpt into the development guest with all the banks enabled. Open a fresh connection for each scene. Record the WebSocket meter response at approximately 0.5 s, then every 702 ms, seven observations per excerpt. Use the first response at or after each mark within 42 blocks. A missing observation or unavailable bank produces no proposals. Count the missing opportunities, including fallback to speech-only mode.

## Decision and comparison

The existing rule offers the three strongest estimates above −63 dBFS. Test one extra restriction. Omit estimates more than a fixed distance from the current strongest channel. Choose a single distance for every channel from 3, 6, 9, 12, 15, 18, 21, 24, 27, 30 and 36 dB, or keep the original rule. Choose by micro F0.5 on the first 100 mixtures to favor fewer false suggestions. Ties prefer the original rule. Compare both rules on the last 100 mixtures and show precision, recall, missing polls and the underlying counts. Retain the original measurements whichever rule wins.

A suggestion matches when its class appears in the foreground recipe anywhere in that clip. There is no annotation for each individual time point. Background-only matches count as false suggestions. For the separate per-scene table, combine the labels suggested at least once within a clip. Report all 20 classes, including those with no true positives. An absent class with no suggestion contributes to accuracy, so precision and recall are more informative here.

Run `make meters` on an idle prepared guest. Recheck the published split and reconstruct both comparisons without the guest using `world/.venv/bin/python tests/meter_scores.py --check`.
