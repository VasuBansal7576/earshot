# Where was the virtual audio CPU during a long gap?

In the [original dedicated run](../../docs/evidence/field/quiet/late.json), 239 output intervals exceeded 12 ms. For 225 of these, adjacent source arrivals give the timer pulse interval. In 221 cases this interval itself exceeded 12 ms. That puts much of the delay before the final mix. It does not say which part of the VM, host or guest was busy.

The [earlier clock experiment](../hvf/README.md) changed spin limits and scheduling. This follow-up asks a narrower question. When a long gap appears, where was the thread running virtual CPU 0, the processor on which the audio tick and output run?

## One observer

Build a private copy of the same [qnx-hvf distribution](https://github.com/zzunkie/qnx-hvf/releases/tag/qemu-11.1.3-hvf). Keep the QEMU interrupt controller, the stock guest, scheduling settings, the 250 µs spin limit and the application's actual deadline. Use the existing Apple Silicon counter, the same counter that QEMU uses for the guest virtual timer.

Observe virtual CPU 0 in five mutually exclusive regions.

| Region | Boundaries on the virtual CPU thread |
| --- | --- |
| Timer | Preparing to release the emulator lock for WFI through the return from sleeping or spinning. Also save the requested time. |
| Lock after timer | Just before and just after reacquiring QEMU's big lock following WFI. |
| Hypervisor | From preparing to release the lock for `hv_vcpu_run` through the return and `cpu_exec_end`. This includes guest execution. |
| Lock after exit | Just before and just after reacquiring QEMU's big lock on return from the hypervisor. |
| Other | Everything between these regions. Other emulator activity or a halted CPU can be here. |

Save spans lasting at least 2 ms. Use a fixed, preallocated private file for the samples. Save no audio, register contents, addresses, network data or other process information in it. No tracing API, periodic host poll, privileges, changes to macOS configuration or writes to the original QEMU executable are needed. A process can be descheduled inside any region. In particular, a long interval across a lock call does not prove the lock was contended.

Bracket each stream with the guest's [clock sampler](../../qnx/src/clock.c). Check the virtual timer offset against independent host counter brackets. Match the reported guest and host frequencies. Require each guest bracket to be at most 50 µs wide and the before/after offset estimates to agree within 100 µs. Reject reversed timestamps, missing coverage, an exhausted recorder or a rate or offset change.

## Fixed capture and interpretation

1. First try a 5,000-block instrumented boot as a systems check. Keep it separate.
2. Run two pairs of 20,000-block boots in **off, on, on, off** order. Use the same new binary on both sides. Only the on side collects observations. Use fresh copies of the same verified QNX appliance. Verify 123 installed files, real speech workers, six-millisecond pacing, source samples, guest output, every restart, the complete trace and all returned sequence numbers. The controls leave the hooks in place, so they do not measure the cost of the compiled branches.
3. Use the [same fault scheduler](../../qnx/schedule_trial.py) with 40 main-worker terminations per boot. Use seeds 641710 and 641711 for the two pairs. Retain incomplete recordings. Do not replace a completed stream to improve its result. During the measurement, avoid builds, parallel trials, physical playback and other deliberate loads.
4. Preserve every gap over 12 ms, including holds. Convert host cycles using the midpoint of the first calibration bracket. For each gap show the **single longest overlap** with a recorded region. For the timer region, count only the part after the requested wait. Mark overlaps under 3 ms as unassigned. Report the raw times too. Redo the assignment at both ends of the combined calibration bounds and flag any result that changes.
5. Compare gaps, CPU consumption, host returns and restart windows with observation off and on. This is a diagnostic experiment on one Mac. It cannot identify a kernel scheduling cause, prove an improvement or replace the original scorecard. A proposed fix needs a fresh, separate comparison.

The [QEMU source](https://github.com/qemu/qemu/blob/master/target/arm/hvf/hvf.c) and the pinned qnx-hvf archive describe the execution path. Earlier versions and other machines can behave differently.
