# Can a replacement pick up the same sentence?

In the [kitchen](../web/kitchen/RESULTS.md), the main model took over after about 21 six-millisecond backup blocks. The restarted mix scored below the uninterrupted mix for all twelve additional readers. A large part of the waveform difference followed the return to the main model. The voice estimate uses recurrent state and automatic gain control. The replacement normally starts both from scratch.

## Change to test

Try a short, in-memory checkpoint in an isolated QNX 8 appliance with the [single-core Arm speech engine](../models/c_infer/accelerate/RESULTS.md). The goal is a closer match to an uninterrupted take, without inserting any earlier audio into playback.

* Every eight source packets, let the main speech worker save the model state, gain control and previous gain after processing. Keep two slots in an extension of its own result mapping. Finish writing the inactive slot before publishing the index. The trusted output process has no use for these slots. Keep the mix, limiter, independent monitor, backup process, pulse cadence, process restrictions and deadlines unchanged.
* Only a new main worker in speech mode may restore. Check the completed data, input identity and exact sequence against the current stream and the 64-packet input ring. Reject a checkpoint from another stream, an old, inconsistent or nonfinite state, missing or overwritten input, an excessive backlog or a change in mode. Use bounded catch-up. If the check or catch-up fails, resume the existing fresh-state approach.
* Replay missed input inside the new worker. Never publish any estimate from the history. Require at least four warmup steps as usual. Leave the guest output task free to choose the backup or unprocessed input every tick. The signal path never waits for a checkpoint.
* Checkpoint state can contain information about a voice. Test only the twelve published example conditions and the twelve public readers in the additional pairs. Leave all personal inputs, microphone routes, the appliance used for the original targets and the existing Arm trial unchanged. Keep checkpoint contents in the disposable guest. Never export them. A consistency check detects accidental corruption. It cannot make a worker that supplies arbitrary data trustworthy.

## Before measuring

Run host controls for incomplete writes, bad state, wrong stream, missing input, time and work limits, cold start and return to live sequence. Compare the state and next output of the actual Arm model with an uninterrupted copy after replaying a known gap. Check a private pilot before the comparison. Keep pilot data separate.

## Test on the guest

Use four clean boots. Save and restore state on the middle two. Use the same instrumented build with the feature disabled on the two outer boots. Run all 36 [kitchen slots](../web/kitchen/PROTOCOL.md) once in the same fixed order on every boot. Keep the first complete take for every slot, record interruptions separately and verify all installed files, worker denials, packet identities, peaks, logs and replacement signals. Use the default speaker and rest faders for the café preset, no profile, individual tracks off and experimental horn off. Use the ten-packet recorded stream on loopback and request the restart directly from the bridge when the chosen packet returns. No physical playback. Avoid deliberate background loads.

Measure the position error, number of backup and raw blocks at the signal, time from signal to the first main return, replay count, digital peak, warning overrides, silent blocks, held ticks and every interval over 12 ms. Include startup and all other mismatches in the signal scores. No late run is replaced. Keep all four sets of results separate. These are new trials with a different engine and transport from the browser kitchen.

## Interpretation

Use the same SI-SNR and fixed 64-frame alignment as the kitchen. For each additional reader and boot, subtract the steady score from the restarted score. Compare the two methods within each adjacent pair of boots, calculating the change in that difference for each of the twelve readers. Report medians and signs. Keep the three-level example out of those medians. Include the largest loss and the closest and farthest match to uninterrupted audio.

Call the result worth further listening only if **both pairs** show a median improvement of at least 1 dB, at least nine of twelve paired differences improve in each pair, all requests replace the intended process, no entire output block is silent, and the highest observed time back to the main model with recovery is under 350 ms. Report additional time on the backup even if the quality test passes. Failure to return is a miss. Make no default change. This is an exploratory comparison on reused speech with one kitchen, one Mac and no listener judgments. It cannot certify recovery in general or change any of the 18 original test results.
