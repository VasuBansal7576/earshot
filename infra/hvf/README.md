# Can the host help keep six-millisecond time?

The mixed-workload [million-block recording](../../docs/evidence/field/) returned every source block. Some finishes were more than two periods apart. In many cases the QNX tick that released audio was already late. A short QNX processing time alone cannot explain or fix these gaps.

This optional experiment changes the way a Mac runs one virtual CPU. It does not change the QNX graph, filter responses, watchdog, WAVs or timing threshold. Keep the stock executable for normal use and for the independent, quieter million-block run.

## Four settings

| Code | qnx-hvf 11.1.3 | WFI spin limit | Additional request |
| --- | --- | ---: | --- |
| A | Published executable | 250 µs | None |
| B | Published executable | 1,000 µs | None |
| C | Local build | 160 µs | None |
| D | Same local build | 160 µs | Time constraint for vCPU 0 |

WFI is the guest instruction that waits for an interrupt. A longer spin can reduce wakeup time at a cost in CPU. A versus B isolates the spin limit. C versus D isolates the scheduling request. Comparing A with C changes both the spin limit and the build.

[The optional code](earshot-policy.h) waits at least 12 seconds after the first WFI on the output core. It uses Apple's [thread time constraint API](https://developer.apple.com/library/archive/documentation/Darwin/Conceptual/KernelProgramming/scheduler/scheduler.html) for a preemptible 350 µs of computation within 700 µs per millisecond. It logs the kernel's return value and checks the parameters roughly every 30 seconds. A readback is a sample of policy state, never a scheduling guarantee. The code does not retry or override revocation. No other process or operating system setting changes. Quitting this private VM ends the experiment.

## Frozen comparison

* Run four rounds in the orders **ABDC, BCAD, CDBA, DACB**. Each setting occupies every position once. Each of the twelve possible directed within-round transitions occurs once.
* Use a fresh private copy of the same stopped ARM64 QNX 8.0.0 appliance on each boot, four vCPUs and 2 GiB. Check the boot image and 123 installed files. Use loopback networking and no physical audio. The saved phone page in this appliance predates the subsequent shortcut experiment. No phone page is opened in this test.
* Send 20,000 stereo blocks of 96 frames at 16 kHz per boot, four in flight. Check all sent samples against four repeats of the 30-second conversation scene. Check every returned block for ordering, zeros, near silence and invalid values.
* Ask the guest to kill only its own BIG worker 40 times per boot. Within each band of 500 source blocks pick an offset from 150 to 350 using Python Random, seed 77021 plus the zero-based round. Use the same targets within each round. Retain the actual position, worker IDs, signal and replacement evidence. A request without a matching guest log and replacement does not count.
* Count every pair of consecutive QNX output finishes more than 12,000,000 ns apart, including repeated ticks. Report total and worst, how many half-second post-signal windows overlap a late pair, BIG share, held ticks, host return timing and emulator CPU seconds per elapsed second. Windows start with the pair spanning the guest's signal timestamp. Include the last pair beginning before the half-second boundary. Guest and host timestamps are never subtracted from each other.
* The primary outcome is the total number of late intervals for each 80,000-source-block condition. Report the four within-round differences for B minus A and D minus C. Include every completed recording, even if the request was denied or its readback changed. Never replace an unfavorable result. If setup or acquisition cannot produce a verifiable recording, retain the failure and repeat that slot on a new private boot. Stop after two failed attempts in that slot. The summary must list all incomplete attempts.
* This is a small, single-host comparison with repeated measures. The host can still be preempted, run other tasks or change power state. These results do not substitute for a million-block run, a physical listening test, a battery measurement or a real-time guarantee.

## Run on an Apple Silicon development Mac

Use the project setup and a stopped, verified appliance. The experimental build additionally uses Xcode command line tools, uv, and Homebrew glib, libslirp and pixman. Inspect the [build script](build.sh) first. It downloads the SHA-256-pinned [qnx-hvf source archive](https://github.com/zzunkie/qnx-hvf/releases/tag/qemu-11.1.3-hvf), applies the [small WFI hook](insert.py) in a temporary directory, builds only the AArch64 system emulator, checks the Hypervisor entitlement and leaves the executable under the ignored `infra/hvf/out` directory. No replacement or installation of a system emulator is needed. The hook and QEMU build changes use GPL-2.0-or-later. No QEMU executables, QNX binaries, images or keys are distributed here.

```sh
bash infra/hvf/build.sh
world/.venv/bin/python qnx/schedule_trial.py --smoke D
caffeinate -i world/.venv/bin/python -u qnx/schedule_trial.py
# Use the complete series directory printed by the last command.
world/.venv/bin/python qnx/schedule_results.py --publish "$SERIES"
world/.venv/bin/python qnx/schedule_results.py --check
```

The smoke recording lasts about 30 seconds and is excluded from the comparison. The full comparison needs about 40 minutes, room for a private disk clone and roughly 650 MB of local recordings. Use `--resume "$SERIES"` after an interruption. Leave both application and emulator builds unchanged.
