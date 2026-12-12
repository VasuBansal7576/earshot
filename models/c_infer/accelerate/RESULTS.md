# Speech on one Arm core

[Explore the four runs](../../../site/compute.html) · [Protocol](PROTOCOL.md) · [Raw measurements](../../../docs/evidence/field/native/) · [Long test design](ENDURANCE.md)

The optional C engine ran the main speech model on **one** Arm virtual CPU. Its 99th-percentile step time was 28.0% lower in the first paired comparison and 26.0% lower in the second. QEMU used 26.1% less CPU time on average. The microphone, network, operating system and speaker can all add delay after a model becomes fast enough. Both engines still produced output gaps longer than 12 ms in the VM.

## Where the time went

The original C implementation visited long rows of weights repeatedly in each recurrent layer. The [new kernels](../native_cells.h) pack a second copy of those weights into 32-column panels once when the model loads. They reuse values across four projections, compute Fourier products with Arm vectors and approximate recurrent activation functions over smaller intervals. The checkpoint and streaming state layout are unchanged. The fourth column below counts steps longer than the entire 6 ms audio period.

| Single-thread runner | Median | p99 | Over 6 ms / 10,000 | Longest |
| --- | ---: | ---: | ---: | ---: |
| Large, original C | 8.082 ms | 8.404 ms | 10,000 | 17.966 ms |
| Large, Arm SIMD | 1.901 ms | 1.942 ms | 2 | 6.707 ms |
| Small, original C | 3.516 ms | 3.676 ms | 15 | 10.002 ms |
| Small, Arm SIMD | 0.847 ms | 0.881 ms | 0 | 1.985 ms |

All four [QNX trajectories](../../../docs/evidence/field/native/steps.json) used the uninterrupted PyTorch output as their reference. Both optimized runs reproduced the first 100 outputs exactly after resetting. For the large model the maximum absolute audio difference was 3.36 × 10⁻⁸ or less and the output SNR was 117.86 dB. For the small model those figures were 2.43 × 10⁻⁸ or less and 123.30 dB. The largest absolute final state difference was below 5.35 × 10⁻⁵. Each C model structure grew from 2,928 to 789,360 bytes. Each runner also needed 137,880 bytes of working space, the original weights and recurrent state. These figures do not include the rest of a worker process.

## Same audio through the full graph

The regular worker uses ONNX Runtime for QNX with two threads for the large model. Comparing it against the optimized worker requires another experiment. The [paired runs](../../../docs/evidence/field/native/summary.json) used four separate boots of a private copy of the appliance. All four returned the same 105,000 source blocks in order. There were no silent returns and no missing monitor timestamps. The p99 columns use the first 100,000 completed steps of each model. The remaining counts cover the whole recording.

| Boot | Engine | Main p99 | Backup p99 | Main steps over 6 ms | Missing main completions | Main selected | Mean QEMU cores |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | ONNX Runtime | 3.062 ms | 1.783 ms | 93 | 116 | 104,714 | 2.037 |
| 2 | Arm SIMD | 2.205 ms | 1.245 ms | 80 | 73 | 104,770 | 1.404 |
| 3 | Arm SIMD | 2.488 ms | 1.253 ms | 106 | 54 | 104,766 | 1.452 |
| 4 | ONNX Runtime | 3.363 ms | 2.178 ms | 163 | 110 | 104,608 | 1.829 |

An absent completion has no duration. It is counted separately from a completed step over budget. Selection is another decision made by the output process. The Arm runs together produced 99 fewer missing main completions and 214 more selections of the main model. The clock of that process still had long gaps.

| Boot | Backup selected | Room selected | Held ticks | Guest gaps over 12 ms | Longest guest gap | Host return gaps over 12 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 180 | 106 | 10 | 19 | 24.58 ms | 57 |
| 2 | 136 | 94 | 7 | 13 | 21.33 ms | 50 |
| 3 | 150 | 84 | 6 | 20 | 20.53 ms | 53 |
| 4 | 257 | 135 | 15 | 18 | 17.76 ms | 61 |

All six [prespecified checks](PROTOCOL.md) passed. Boot 3 had more late guest intervals than boot 4. The environment varied enough that the regular engine also beat the 4.5 ms worker goal in both of these boots, although it missed in an [earlier stream](../../../docs/evidence/field/STREAM.md). There are only two runs per engine. QEMU process CPU time includes the guest and emulator. It cannot tell us a wearable’s battery life or temperature.

The [default application](../../../README.md) continues to run ONNX Runtime. The acceleration applies to the two speech estimates. The optional sound-class models retain their original implementation. The [18 original checks](../../../docs/evidence/field/RESULTS.md) still refer to the original deployment.

## Recheck

Run `world/.venv/bin/python tests/native_execution.py` to reconstruct the comparison from the published worker timings, counts and file hashes. Run `world/.venv/bin/python web/compute/build.py --check` to compare the interactive view against the same records. To repeat the measurements on a licensed development machine, follow the [build and recording steps](PROTOCOL.md#reproduction).
