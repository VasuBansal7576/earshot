# Does downloading the logs change the sound?

The [mixed workload](evidence/field/soak/endurance.json) produced 152 QNX intervals over 12 ms. Several of the longest gaps fell near a log download. The Mac was also running other jobs. File modification times are approximate and this observation alone cannot attribute the delays.

## Prospective check

On the idle development guest, replay 96 seconds of the same simulated conversation, four stereo blocks in flight and the dedicated guest’s 1 ms TCP acknowledgement setting. No microphone, physical output or deliberate worker faults. Use one existing, closed log rotation with at least 24 MiB and enough remaining space in the active log for the test. Keep the application running. No executable or application configuration changes.

| Code | Once per window |
| --- | --- |
| A | Check the file size over SSH. |
| B | Compress the rotation at priority 5 and download it through SSH immediately. |
| C | Compress the same rotation at priority 5 to a private QNX shared memory file. Download it after the PCM stream ends. |

Use six rounds in the order **ABC, CBA, BCA, ACB, CAB, BAC**. Every setting occupies each position twice. Begin the first operation three seconds after starting the bridge process. Start one every five seconds. Count from each operation’s actual host start through the start of the next. For the last window use five seconds. Exclude the short lead and tail from condition comparisons but keep the entire recording for integrity checks.

Score a host interval by the time of its second packet. Assign QNX output intervals to a window by the returned source sequence of the second tick. A held tick carries the previous source sequence. The clocks have independent origins and can include queueing, so this is an approximate assignment at boundaries. Count intervals **over 12 ms** on each clock. Keep compressed downloads in memory and decompress both sets after the run. Require all twelve transfers to decode to the same length and SHA-256 as the reference.

Use deferred logging for the next endurance test only if neither total increases and at least one falls against B. Keep the immediate route on a tie, incomplete data or a failed integrity check. This small experiment informs the setting for a run on one Mac. It does not establish that SSH causes previous stalls.

## Result

The [18 windows](evidence/field/transfers/results.json) included 6 immediate downloads and 6 staged copies of the same 25,167,802-byte rotation. Every copy passed the length and digest checks. The next test keeps **immediate downloads**. Both transfer conditions had one late host interval, while staging added one late guest interval in this small sample.

| Action | Host gaps over 12 ms | QNX gaps over 12 ms | Longest host gap | Longest QNX gap |
| --- | ---: | ---: | ---: | ---: |
| File size only | 1 | 2 | 22.122 ms | 17.625 ms |
| Download immediately | 1 | 0 | 15.125 ms | 10.107 ms |
| Stage until the end | 1 | 1 | 23.497 ms | 17.216 ms |

Use [the two series of timestamps](evidence/field/transfers/times.json.gz) to recompute the assignment. Run `world/.venv/bin/python qnx/archive_compare.py --check` without a guest.

## Retention and recovery

[The collector](../qnx/deferred_trace.py) accepts closed log names only. It checks the declared size, caps total staging at 128 MiB including room for the next fragment, and falls back to direct transfer if needed. Active fragments always transfer directly after the recording. It checks byte count, gzip CRC, decompressed length and on-disk identity before removing each named temporary object. Transfers are logged in the private run directory. The [endurance checker](../qnx/verify_endurance.py) still demands a complete, ordered sequence and matches faults to guest records.

```sh
world/.venv/bin/python tests/deferred_trace.py
world/.venv/bin/python qnx/archive_compare.py --smoke
world/.venv/bin/python qnx/archive_compare.py --run
```

The first command stays on the host. The other commands require an idle, instrumented development guest with a complete closed rotation, as after `make timing`. The pilot writes to a new private directory inside `bridge/out`. No payload from those logs belongs in the public comparison.
