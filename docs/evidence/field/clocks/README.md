# Six-millisecond clock comparison

Apple M4 (Mac16,12), macOS 26.2, virtual QNX 8.0.0. Four fresh boots per setting, 20,000 source blocks per boot and 40 confirmed BIG worker kills per boot. See the [frozen protocol](../../../../infra/hvf/README.md) for the limits and exact order.

A and B use the published qnx-hvf build at 250 and 1,000 µs. C and D use our build at 160 µs. Only D requests a time constraint for vCPU 0. 4 of 4 requests succeeded. 20 of 20 sampled readbacks matched.

| Setting | Guest intervals >12 ms by round | Total | p99 (ms) | Worst (ms) | Kill windows >12 ms / 160 | BIG share | Held ticks | Host gaps >12 ms | Mean emulator cores |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 8, 3, 5, 9 | 25 | 6.142 | 28.717 | 4 | 93.7% | 14 | 63 | 2.04 |
| B | 5, 9, 2, 6 | 22 | 6.073 | 32.428 | 11 | 92.3% | 8 | 57 | 3.31 |
| C | 5, 2, 5, 4 | 16 | 6.185 | 23.351 | 5 | 95.0% | 4 | 28 | 1.84 |
| D | 1, 3, 5, 2 | 11 | 6.022 | 21.876 | 7 | 94.3% | 3 | 35 | 2.07 |

## Within-round differences in late intervals

* B minus A gave -3, +6, -3, -3. Total -3.
* D minus C gave -4, +1, +0, -2. Total -5.

A negative difference means fewer late intervals. Four repetitions on one Mac cannot establish general performance. Host return gaps do not include speaker playback. CPU is the emulator's process time divided by elapsed time, across four virtual cores.

## Integrity

| Setting | Source blocks | Zero returns | Near silence | Missing monitor | Lost trace | Dropped transport |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 80,000 | 0 | 0 | 0 | 0 | 0 |
| B | 80,000 | 0 | 0 | 0 | 0 | 0 |
| C | 80,000 | 0 | 0 | 0 | 0 | 0 |
| D | 80,000 | 0 | 0 | 0 | 0 | 0 |

Incomplete attempts before the 16 verified recordings numbered 0.

[All timestamps](ticks.json.gz) · [Per-boot data, signals and method](results.json) · [Verifier](../../../../qnx/schedule_results.py)

Each compressed record includes guest rows in the order finish time, source sequence, lane (0 RAW, 1 SMALL, 2 BIG) and hold flag. Host rows contain send and receive times. Every time column starts with an absolute value in nanoseconds, then signed differences. Accumulate each independently. The two clocks have unrelated origins. The signal and acknowledgement arrays retain absolute guest timestamps. The offline verifier rebuilds timing, counts and windows. PCM checks were made on the original files, identified by their hashes. Regenerating audio needs the appliance.
