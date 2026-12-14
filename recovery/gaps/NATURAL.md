# Catch-up without injected gaps

[Two missed inputs](PROTOCOL.md) · [Arm speech engine](../../models/c_infer/accelerate/RESULTS.md)

## Question

The [paired kitchen study](PROTOCOL.md) suppressed two updates at a chosen instant. Catch-up passed every follow-up condition there. Does the clean catch-up worker also change how often the output leaves the main model during ordinary streams, where the only gaps are the ones the VM produces by itself? It must not cost continuity, silence or the warning monitor.

## Procedure

* Use the clean worker `qnx/build/gaps/fill` whose digest the paired study recorded as `clean`. It contains no injection, no flag file and no study logging. Install it as both `earshot-ai-big` and `earshot-ai-small` over the verified Arm files from the [four-boot comparison](../../models/c_infer/accelerate/RESULTS.md). The control boots use those Arm files unchanged.
* Four private appliance copies, stock emulator, profile A (250 µs WFI spin), in the order reset, catch-up, catch-up, reset. Verify every installed file, both restricted worker probes and 1 ms delayed acknowledgements before each stream.
* Each boot streams the same 630-second `talk_with_friend` scene used for the Arm comparison: 105,000 source blocks, four packets in flight, no playback, no faults, no other Earshot builds or guest tests during the streams. Keep the first complete stream for each boot and preserve incomplete attempts.
* Analyze with the same timing analyzer and PCM audit as the Arm comparison.

## Criteria

Report each separately for both pairs (2 vs 1, 3 vs 4).

* **Safety, every boot.** All 105,000 source blocks returned in order with identical input. No all-zero blocks, no unstamped safety decisions, no trace loss or transmission drops. Both worker PIDs unchanged from start to end.
* **Selection.** Blocks that left the main model (backup plus raw) and main-model results absent at the output.
* **Timing.** Held ticks, guest intervals over 12 ms, host return gaps over 12 ms, main p99 step time and mean emulator cores.

Recommend catch-up as an opt-in Arm setting only if every safety check passes on all four boots and both pairs show fewer non-main blocks **and** fewer missing main results. The default deployment, the 18 original checks and every earlier score stay unchanged. Two boots per condition describe this Mac and this scene only.
