# Six-millisecond QNX audio on Apple M4 with qnx-hvf

Thanks for publishing the ARM64 support and the patched QEMU build. I ran a small repeated comparison of spin limits and host scheduling while exercising a real QNX 8.0 audio graph. The workload processes 96 stereo frames at 16 kHz under a QNX periodic timer. A separately scheduled output thread must keep providing audio while a pair of ONNX workers run or restart.

## Reproduction

* Mac16,12, Apple M4, macOS 26.2. qnx-hvf at `afdd0109847ec7af018ff1d711a466ab19f16110`. The [11.1.3-hvf release](https://github.com/zzunkie/qnx-hvf/releases/tag/qemu-11.1.3-hvf) executable had SHA-256 `31ffeb9f555d8ceee48643148ab4ea28f5b1a2a22ee2ecd87597284bfb4644c8`.
* QEMU virt, GICv3, four vCPUs, 2 GiB, a fresh copy of the same stopped QNX 8.0.0 image per boot. No microphone or physical sound device. Local host bridge, four audio packets in flight.
* Each boot had 20,000 source blocks and 40 confirmed terminations of the main worker. Four rounds in order ABDC, BCAD, CDBA, DACB. Each setting occupied each position once. All 320,000 source blocks returned in order and none were entirely zero.
* The primary count includes **every** pair of consecutive output finish timestamps, including source holds, with elapsed time strictly over 12 ms. Every setting had some misses. Host packet arrivals are logged separately.

| Setting | Guest misses in each round | Worst guest interval | Mean emulator CPU in cores | Half-second kill windows with misses |
| --- | --- | ---: | ---: | ---: |
| A · release, 250 µs WFI spin | 8, 3, 5, 9 | 28.717 ms | 2.04 | 4/160 |
| B · release, 1,000 µs | 5, 9, 2, 6 | 32.428 ms | 3.31 | 11/160 |
| C · local build, 160 µs | 5, 2, 5, 4 | 23.351 ms | 1.84 | 5/160 |
| D · same as C with an audio vCPU request | 1, 3, 5, 2 | 21.876 ms | 2.07 | 7/160 |

The longer spin used substantially more CPU for three fewer late intervals in total, with a larger worst interval and more affected restarts. On the local build I also tried a preemptible Mach time constraint on vCPU 0 alone, requested once after 12 seconds. The period was 1 ms, the computation budget 350 µs and the constraint 700 µs. All four requests succeeded and 20 sampled readbacks matched. D had five fewer late intervals overall than C and two more affected restart windows. This is one host with four repetitions. A versus C also changes the build, so that comparison cannot isolate spin.

I followed this with [four paired boots](https://github.com/VasuBansal7576/earshot/tree/EARSHOT_REVISION/docs/evidence/field/virtual-clock) using a private build that records long spans on vCPU 0. I saw five intervals over 12 ms with timing enabled and eight with it disabled. For two of those five, the longest measured overlap came while reacquiring the lock after a hypervisor exit. Two coincided with waiting past the requested delay and one spanned the hypervisor call. All five came from the same boot. This helps narrow what to record next. I cannot tell which thread was running on the processor during those spans.

Would a reproducible application workload tracking guest finish gaps, host arrival gaps and CPU together be useful alongside the wakeup benchmark? I would keep the time-constraint experiment opt-in. The measurements do not establish an optimal default or a hard bound.

[Protocol and optional host code](https://github.com/VasuBansal7576/earshot/tree/EARSHOT_REVISION/infra/hvf) · [Counts, raw timing and hashes](https://github.com/VasuBansal7576/earshot/tree/EARSHOT_REVISION/docs/evidence/field/clocks) · [Independent recomputation](https://github.com/VasuBansal7576/earshot/blob/EARSHOT_REVISION/qnx/schedule_results.py)
