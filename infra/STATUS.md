# QNX on Apple Silicon

The secure development image runs QNX 8.0.0 aarch64le on the QEMU virt board
with four virtual CPUs, 2 GiB and HVF. See [BUILD](../BUILD.md) for installation,
licensed prerequisites and the current run commands. The old installation and
account recovery notes have been retired. No SDK, keys or VM images ship here.

| Profile | SSH | Room and voice | Controller | Purpose |
| --- | --- | --- | --- | --- |
| a64-secure | 2222 | 7000 and 7002 | 7001 | Interactive work |
| Private recheck of a64-secure | 12222 | 17000 and 17002 | 17001 | Fresh qualification |
| a64-appliance | 2233 | 7100 | 7101 | Isolated, autostarted fault tests |
| a64 | 2222 | 7000 and 7002 | 7001 | Initial toolchain check only |

QEMU forwards to loopback. The interactive and recheck machines have separate disks and port ranges. The appliance ports are exclusive to one experiment at a time.
The private recheck uses a trusted local HTTP probe. It connects to the forwarded socket on port 17001 and addresses the guest controller at its ordinary loopback authority, `127.0.0.1:7001`. Browser traffic on 17001 remains unsupported. The recheck also sends the offline class separator’s input through its own SSH connection on 12222.
The development image confines the AI workers. Other roles remain permissive
for tracing and debugging. Keep the machine and its local accounts trusted.

The [installed package list](sdp8-packages.txt) includes 238 SDP package and revision pairs from this Mac. The baseline was `8.0.0.00141T202311271501L`. In particular this build used GCC `12.2.0.01008T202610011452L`, mkqnximage `0.6.0.06031T202610011839L`, QEMU virt support `0.2.1.00087T202507241124L` and QPLMS `2.0.1.00009T202602121736L`. [The separately obtained ONNX Runtime libraries](../models/qnx_ort/PACKAGES.md) come from the QNX repository.

Run `make doctor` to check this checkout’s local SDK paths, QEMU identity and SSH files. It does not contact a guest or activate a licence.

## First toolchain check on 11 December 2026

The cross compiler was qcc 12.2.0 with `gcc_ntoaarch64le`. The unmodified
initial image returned these results from [hello.c](hello.c) and
[timer_sanity.c](timer_sanity.c).

```text
Hello from QNX 8.0 aarch64le!
policy=SCHED_FIFO priority=20 clock=CLOCK_MONOTONIC resolution_ns=1000000
period_ns=6000000 samples=10000 elapsed_ns=60000617000
late_gt_1ms=9 late_gt_6ms=0 early=0 max_lateness_ns=3115959 mean_lateness_ns=602319
```

This measured 10,000 absolute clock sleeps in a single FIFO thread. The
audio service uses a separate timer pulse, a per-timer tolerance request
and independent safety and output processes. See the
[recorded tests](../docs/evidence/field/) for the audio measurements.
