# Where the virtual CPU spent time

[Question and method](../../../../infra/ticks/README.md) · [All clocks](regions.json.gz) · [Every match](summary.json) · [Calculation](../../../../infra/ticks/report.py)

Mac16,12, macOS 26.2, QNX 8.0 on four virtual CPUs. Each fresh boot processed 20,000 six-millisecond stereo blocks and replaced the main worker 40 times. All 80,000 inputs returned in sequence. The guest reported no dropped output, missing monitor decision or unexpected exact silence.

## With the observer off and on

A late interval exceeds 12 ms between two successive outputs. The host column counts gaps in received packets separately. A restart window covers the half second beginning with the confirmed signal.

| Boot | Observer | Guest late | Worst guest gap (ms) | Restart windows with gaps / 40 | Held ticks | Host late | Mean CPU cores |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | off | 6 | 15.513 | 3 | 3 | 15 | 1.98 |
| 2 | on | 0 | 11.180 | 0 | 2 | 13 | 1.90 |
| 3 | on | 5 | 16.336 | 2 | 3 | 12 | 2.17 |
| 4 | off | 2 | 13.188 | 2 | 3 | 12 | 2.01 |

The instrumented boots had 5 late intervals and the two controls had 8. Both modes contain the compiled hooks. Only the instrumented runs read clocks and record spans.

## During the instrumented gaps

For each long output interval, locate the longest single overlap of at least 3 ms with a region of the virtual CPU 0 thread. For the timer, first subtract the programmed wait. The trace keeps every span lasting at least 2 ms. Small waits can add up without an assignment.

| Longest qualifying overlap | Count |
| --- | ---: |
| Sleep or spin beyond the requested wait | 2 |
| Reacquiring the emulator lock after waiting | 0 |
| In or around the hypervisor call | 1 |
| Reacquiring the emulator lock on exit | 2 |
| Other virtual CPU work | 0 |
| No qualifying overlap | 0 |

Moving the conversion to the ends of the measured calibration brackets changed the chosen span or label in 0 intervals. A host thread can be descheduled in any region. A long lock call cannot by itself establish what kept the caller from progressing. These measurements do not separate the guest, emulator and macOS contributions within a region.

## Reproduce

On the provisioned Mac, use an idle appliance image and run each command in order. Keep the pilot separate. The last command works in the public checkout using only Python and NumPy.

```sh
bash infra/ticks/build.sh
world/.venv/bin/python infra/ticks/controls.py --writer
world/.venv/bin/python infra/ticks/record.py pilot
world/.venv/bin/python infra/ticks/record.py paired
world/.venv/bin/python infra/ticks/report.py --check
```

Pass the new paired folder to `report.py --inspect PATH` to compute the same comparison without changing these records. The compressed file contains the exact recorder headers, retained counter spans, clock brackets, guest intervals, packet clocks and guest confirmations. The [verifier](../../../../qnx/schedule_results.py) also checks every sequence, hold, lane, signal and replacement against the per-boot totals.
