# Incomplete worker recording

The first 105,000-block paced run on this build failed the complete-worker check. The Mac was also scoring the class study. The raw recording is retained locally as `bridge/out/field-timing-loaded`. See [output and observed steps](partial.json), [scheduler excerpt](kernel.json) and [diagnostic code](../../../../qnx/incomplete_timing.py).

The QNX mixer received 105,000 inputs, emitted a return for every sequence, repeated 16 ticks and recorded 39 output intervals longer than 12 ms. The largest was 54.075 ms. No source block was missing or all-zero. All output ticks and all transmit timings were recovered.

The worker logger follows a ring of 64 source IDs. BIG's published position advanced from 62,003 to 62,091 and later from 68,871 to 68,963 between checks. No BIG result was visible at the mixer for the 178 intervening inputs. SMALL served 133. RAW served 45. A worker can skip old inputs and then withhold results for four warm-up blocks. The gaps alone cannot establish which other results, if any, the logger missed.

The surviving BIG records had a 7.37 ms p99 compute time under this load. SMALL had a 4.70 ms p99. Treat both as partial observations. The [strict timing analyzer](../../../../qnx/timing_run.py) rejects this recording, including both markers. The independent 100,000-step isolated model benchmark has a different workload and is reported separately.

```sh
world/.venv/bin/python qnx/incomplete_timing.py bridge/out/field-timing-loaded docs/evidence/field/loaded/partial.json
```
