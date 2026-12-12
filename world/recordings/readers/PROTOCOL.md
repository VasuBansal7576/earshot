# Can a reader alone open a muted room?

The first reader in [Café 78](../../../site/passing.html#opening) reproduced a siren response without any other sound. That sentence came from a modelled room. How often does the same detector open for the underlying audiobook recordings?

## Material

Use both complete [LibriSpeech](https://www.openslr.org/12/) clean evaluation splits, dev-clean and test-clean. There are 2,703 and 2,620 FLAC files from 40 readers each. Test files in lexicographic order within each split and report the two sets separately. These readers have been used elsewhere in Earshot. Neither split was manually screened for background sounds.

Read every 16 kHz mono recording from beginning to end. As in the [earlier recording test](../PROTOCOL.md), scale each whole file by its own peak and round to signed integers in [−8192, 8192]. Keep silent files silent. The [guest probe](../probe.c) accepts up to 31 seconds. For each of the 15 longer files, split once at the midpoint rounded down. Keep both parts in order with the same gain. Start each part with clear detector state.

## Fixed test

* Use the existing restricted QNX mute probe. Test the normal detector at a peak of 0.25, the same detector at one eighth that level, and the experimental horn option at 0.25. Feed the same samples to both channels and set every gain to mute. One batch per reader. Keep each first complete response and any incomplete attempts. Verify the role, inputs and installed application. This tests the signal code inside a QNX process. Live scheduling is a separate experiment.
* Save every decision for every 96-frame block, including the last block padded with zeros. Exclude the additional flush block from classification counts. Measure aligned output energy and digital peak including the flush. Count an opened block whenever the code is nonzero. Count an episode at a change from zero to nonzero or at the first block of a part if already active. A file and a reader count at most once per condition when reporting how many opened.
* Report original duration, episodes per hour of original audio, readers and files with any opening, classes, open blocks and aggregate energy under those blocks. These resets make the rate different from the [earlier continuous hour](../../../docs/evidence/field/negative-982451.json). An opening on an audiobook clip could reflect a background sound.
* For each split, offer the first part with any normal-condition opening, and the part with the highest count of open blocks at that setting. Keep the first in a tie and deduplicate. If none opened, use only the first part for that condition. Also offer the first part in each split with a horn classification under the experimental setting, if any. Check all three versions of the examples using the browser implementation. Keep any disagreements visible and preserve the other results as records only.

This follow-up was designed after the Café 78 source test. Leave the detector, thresholds, guest application and original targets unchanged. These results cannot establish protection or reliability in another environment.

## Repeat

After [setup](../../../BUILD.md), run `make readers-prepare` with both original clean splits present. This fixes the original hashes, frame counts, quantization and part boundaries locally. Use `make readers-study` in a separate checkout without previous results. `make readers-check` rechecks the public records and plays selected samples into WebAssembly without a guest or audio device. Speech is CC BY 4.0. See [credits](../../../CREDITS.md).
