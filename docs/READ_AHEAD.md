# Feeding a known recording to the guest

The first independent rebuild stopped before parity because its local HTTP probe used the wrong forwarded authority. The next rebuild progressed to the hearing comparisons. Three attempts at the moderate kitchen take had at least one repeated input before the last source block. A repeated input changes the state seen by the next inference. Removing that row from a chart cannot recover the audio we wanted to score.

Those recordings used four packets in flight. The Mac sends replacements as QNX returns packets. During each of the three problem takes, the Mac received fewer than four packets over a period of at least 22 ms close to the hold. This is an observation of two clocks, without a claim of causality.

## Paired test before rebuilding again

* Use the development QNX guest, both real workers, the standard preset, the moderate profile and a 1 ms guest TCP acknowledgement setting for the duration of the test. Feed the exact same 30-second kitchen file eight times. Use the order **4, 10, 10, 4, 10, 4, 4, 10**. There are four adjacent pairs. Each condition comes first twice. No faults, playback or other deliberate load.
* Verify all inputs, packet sequence, sample peaks against the QNX log, request state and every output count. Report midstream holds by recording, total holds, slow guest and host intervals, and the time between send and return. Keep the final trailing holds separate. Do not retry a capture to improve its result.
* Use ten packets for the next independent **offline hearing comparison** if it has no midstream holds in all four takes, or if it has fewer total midstream holds than four. Otherwise keep four and investigate before another rebuild. The measurement uses known prerecorded sound and can wait for packets. Record the chosen setting for every hearing condition and every excluded take. Apply the original retry and scoring criteria.
* Do not change microphone traffic, the normal bridge default, the model deadline, the fault schedule, the one-million-block driver or the original results. Ten packets can put an additional 36 ms of source material into a queue. This would undermine a low-latency live test.

## Separate check on the interrupted file

The first eight takes all used the original benchmark file and had **zero midstream holds with both windows**. The rule above selects ten for the independent offline rebuild. There is no evidence of a reduction from the eight takes alone.

When joining the first eight inputs to the three failed kitchen inputs, the sample hashes differed. The original generator used at most the first 90 seconds of each Freesound preview. The fresh download path decoded everything. This changed the segment selected by the random generator, even though the seed and MP3 digests were identical. Correct the decoder before any new qualification. Require all 206 new mixes, all isolated components and all dry targets to match the published inputs.

Keep the failed takes. Repeat the same eight file tests once using their exact untrimmed kitchen mixture, starting from the verified hash on the same development guest. Report this extra series separately. It cannot change the packet choice or the original results.
