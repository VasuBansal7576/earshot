# A hundred minutes on the single-core speech engine

[Short crossover](PROTOCOL.md) · [Original QNX scorecard](../../../docs/evidence/field/RESULTS.md)

## Question

Does the optional Arm implementation keep the main or backup model available through 1,000 restarts and 1,000 pauses? Short clips can miss rare stalls. The isolated steps passed the audio checks, and the 30-second guest check accepted the worker restrictions. The first shipping-engine control of the four-boot comparison returned all 105,000 blocks and included 19 long intervals when this follow-up was planned. No result from the two timed Arm streams was used to select the long test.

## Procedure

Use the first complete Arm trial. Preserve any incomplete attempts. Use the same optional binary digests as both short Arm trials. Start another private copy of the appliance and check every installed application file before and after replacing the speech library, worker and status binaries. Confirm that both workers are ready in the restricted role. Keep the recording on the Mac with playback off. Do not run another Earshot build, guest test or browser check during the stream.

Use the stock emulator and a 1,000 µs WFI spin as in the [dedicated test](../../../docs/evidence/field/quiet/endurance.json). Request 1 ms delayed acknowledgements for the guest stream. Keep the original recording, seed 55501, fault order, confirmation rules, 100-minute duration and rotation transfers from the [endurance driver](../../../qnx/endurance.py). Collect full guest events and host returns for replay. Verify those with the existing analyzers. Check main-worker identity throughout the run against the independent guest signal log. Include all retries, late intervals, repeat ticks and very quiet blocks.

## Criteria

Report each of the following separately.

* The input is the same 200 copies of the conversation. The guest returns 1,000,000 finite blocks in sequence. There are no silent blocks, transmission drops, invalid inputs or missing trace records. Record the digital peak and count how often input above −60 dBFS fell below −100 dBFS at the output.
* Confirm at least 1,000 main replacements and 1,000 completed pauses of the same process. Report polling time to readiness, interrupted attempts and long intervals in the half-second window beginning with each kill. The restart timing target is **zero** windows over 12 ms.
* Count all intervals between output completions over 12 ms, including stalls elsewhere in the VM. The full timing target is **zero**. Check that the warning monitor was available, that its override was active in all 60 siren windows, and that 120 loud attacks and 20 CPU storms were requested and confirmed.
* Replay the browser queues at the observed packet arrival times. The short default and 120, 480 and 720 ms recording queues have different startup costs. Report the interruptions, post-start waits and dropped frames through the last arrival. These are simulated clocks.

The baseline and experimental runs are on separate boots, so changes between them are descriptive. The four shorter runs are the controlled speed comparison. A full production switch would also need the other application checks repeated on that deployment. This experiment cannot relabel the original gates or replace the independent qualification.
