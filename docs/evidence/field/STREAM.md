# When the model misses the next block

Earshot has six milliseconds of new sound per block. A fast average can hide a late result. The output process can choose the backup or the room for an individual block while a model is busy. It cannot repair a gap when the output process itself does not run in time.

[Explore the late intervals](../../../site/results.html#stream-report) · [Complete session](timing.json) · [Original benchmark](benchmark.json) · [Earlier, incomplete session](loaded/README.md)

## Same models, different work

The isolated [benchmark](../../../qnx/benchmark.py) times one model at a time inside QNX. It is the basis of target 4. The [paced test](../../../qnx/timing_run.py) sends 630 seconds of a prerecorded conversation through the whole running graph. The clock, both models, monitor, output, logging and transport run together. The graph uses the café preset and the normal fitting, with the optional bank of class meters off. The logging process also collected a short [kernel sample](kernel.json). The host did no acoustic playback.

| Session | Main p99 | Backup p99 | Main steps over 6 ms | Backup steps over 6 ms |
| --- | ---: | ---: | ---: | ---: |
| Isolated, 100,000 steps each | 2.658 ms | 1.275 ms | 60 | 0 |
| Paced, first 100,000 completed steps each | 4.577 ms | 2.721 ms | 383 | 47 |
| Paced, all 104,692 main and 104,896 backup steps | 4.499 ms | 2.686 ms | 394 | 51 |

The isolated main model reached the 3 ms p99 target. The first 100,000 completed steps in the live graph **missed the 4.5 ms hard limit**. Using all completed steps just brings the main model under that limit. The two paced rows describe the same recording. They exclude 308 main and 104 backup inputs without a recorded completion, including warm-up and skipped inputs. Model compute covers only the worker call. From arrival to ready, the main p99 was 5.051 ms. The isolated runner uses its sorted sample at index 99,000. The paced summaries use linearly interpolated percentiles.

Of 105,000 distinct inputs, 103,993 used the main model, 783 used the backup and 224 used the room. There were also 11 held ticks. All 105,000 source blocks returned in sequence and none had an all-zero peak. This does not imply uninterrupted sound.

## Compare the right timestamps

There were 27 intervals over 12 ms among the 105,010 consecutive QNX output intervals, including holds. Each fresh input tick also releases the **previous** block for mixing. Compare the two ticks that released a pair of adjacent outputs. With a held frame or a missing boundary stamp this comparison can be unavailable.

* In 25 of the 27 cases the release ticks themselves were more than 12 ms apart. For source 18,438 the outputs were 25.413 ms apart, the release ticks were 25.425 ms apart and the second output finished 22.708 µs after release.
* For source 74,160 the ticks were 6.272 ms apart but the second output took 7.370 ms after release. That produced a 13.630 ms gap. A single explanation does not cover both examples.
* On the Mac there were 66 return intervals over 12 ms and a worst return interval of 36.725 ms. This clock includes transport and host scheduling. Neither clock identifies the cause of a late dispatch. The software does not subtract timestamps across machines.

## Replay without QNX

```sh
uv run --no-project --python 3.11 --with numpy==2.4.6 --with soundfile==0.14.0 qnx/timing_archive.py --check
```

The [checker](../../../qnx/timing_archive.py) reads [stream.ns.gz](stream.ns.gz), verifies its digest, rejoins model steps to their inputs across all holds, recalculates the timing tables and late cases and reconstructs the exact host CSV, including its original SHA-256. The archive preserves an absolute peak per stereo block. This verifies the peak and all-zero counts. To verify the waveform or original trace identities independently would also require the local raw files.

The gzip member begins with one newline-terminated JSON header. Its format is `earshot-stream-v1`. The remaining bytes are whole little-endian vectors, in this order. Durations are signed 32-bit nanoseconds. The header stores the first host send time. The QNX time origin can be chosen freely.

| Count per vector | Contents |
| ---: | --- |
| 105,011 ticks | Arrival delta starting at zero, elapsed to finish, elapsed to monitor or −1, output work, lane code |
| 105,000 sources per worker | Dispatch, compute and time from end of compute to ready. Backup first, main second. Three −1 values mean no result |
| 105,000 sources | Host send deltas starting at zero, then round-trip durations |
| 105,000 sources | Maximum absolute sample of either channel in each 96-frame block, as a float32 |

The lane codes are room 0, backup 1 and main 2. Add 4 for a held tick. Only fresh ticks advance the source sequence. The packer checks every original worker ID, input timestamp and trace rotation before discarding redundant fields.

To record a new session in a development checkout, follow [the setup](../../../BUILD.md), leave the guest idle and run `make timing`. This restarts the development services and replaces this checkout's stream report, archive and scheduler sample. The guest's TCP delayed acknowledgement timer is temporarily shortened to 1 ms. The local source recording stays under `bridge/out/field-timing`. An observer overrun invalidates a complete worker recording. It must stay visible in any report of the experiment.
