# Can one CPU keep the large speech model on time?

The [isolated ORT test](../../../docs/evidence/field/benchmark.json) chose two threads for the main model. In the [whole graph](../../../docs/evidence/field/STREAM.md), the first 100,000 completed calls had a p99 of 4.577 ms, above a separate 4.5 ms goal. That motivates this experiment. Freeze the following comparison before measuring the candidate.

## Change under test

Use the original last-checkpoint speech weights, explicit 160-frame history, recurrence and 64-frame delay. Test a single-thread C implementation with Arm Advanced SIMD. It processes four independent projections together, packs recurrent weights into contiguous 32-column panels once, vectorizes the Fourier products and uses a range-reduced approximation for the recurrent gates. Memory use, including the extra packed copy at initialization, counts. No quantization, model retraining or input/output postprocessing is proposed.

The original QNX application, emulator, two worker processes, scheduler settings, speaker outputs, limiter, detector, controller and optional class models stay in place. Build separate runners for the plain and accelerated C paths. In a private test VM only, direct the speech worker to the new library and give its status a distinct `neon-speech` identifier. The released engine continues to use ONNX Runtime. Preserve both comparisons even if the candidate is slower or less accurate.

## Correctness and timing

1. On the host, exercise the original C implementation and the candidate using the same 2,000-block input. Correct build and implementation errors on the host. All development measurements are exploratory.
2. In a new QNX clone, run 10,000 steps of each implementation per model from an initial state of zeros. Use one vCPU per runner, vCPU 1 for the main and 3 for the backup. Loop the source five times without resetting between repeats. Collect every measured step including the first. Compare every output to the uninterrupted PyTorch reference. Require a peak difference at most 0.0001, audio SNR at least 60 dB, finite state and exact reproduction of the first 100 outputs on reset. Publish the final state error separately. A state difference beyond 0.0001 precludes a claim of state parity.
3. Confirm both workers can run and make valid output with the real access controls, using a 30-second smoke test. Exclude that test from the performance comparison.
4. Compare complete running guests in the order **ORT, NEON, NEON, ORT**. Each run boots a fresh verified copy of the same QNX image. Use the unmodified qnx-hvf release with a 250 µs WFI spin. Restart both variants once before collecting audio, request 1 ms delayed acknowledgments for each trial and verify both worker identities. Play 630 seconds of the same café conversation at four packets in flight, speech and background mode with fitting off. No other Earshot experiment, browser test, kernel capture, build or sound device is active during the timed streams. Preserve each attempt. Repeating a working run to obtain a better percentile is excluded.
5. For each guest report p99 over the **first 100,000 completed steps per model**, all completed calls, number missing a recorded completion, selected lanes, held ticks, missing signals, transport gaps, guest gaps over 12 ms and average QEMU CPU time per elapsed second. Compare within the first two and last two boots. A favorable result for the candidate requires faster main p99 in each comparison, each main p99 at most 4.5 ms, at least 100,000 completed calls per role per trial, no lost source audio or trace, no silent returns, no increase in total missing main completions and no reduction in total main-lane use across its two runs. Report changes in CPU and timing tails even if those goals are met.
6. Keep the original 18 checks bound to their measured deployment. Two clips of 630 seconds cannot replace the million-block trials. A positive performance result here would justify a longer qualification. It alone is insufficient to switch the default engine.

## Reproduction

After the [full build](../../../BUILD.md), prepare both 10,000-step reference sequences and the two C weight blobs using the model tools. The following commands write to separate build and experiment directories. The guest tests need the verified appliance stopped and its loopback ports free.

```sh
bash models/c_infer/accelerate/build.sh host
world/.venv/bin/python models/c_infer/accelerate/measure.py host --count 2000
bash models/c_infer/accelerate/build.sh guest
world/.venv/bin/python models/c_infer/accelerate/measure.py steps
world/.venv/bin/python models/c_infer/accelerate/measure.py smoke
caffeinate -i world/.venv/bin/python -u models/c_infer/accelerate/measure.py compare
```
