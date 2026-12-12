# Earshot on the secure QNX guest

**14 of 18 passed.** The misses are kill-window timing (#5), muted alarm level (#8), exact permission errors (#13) and the combined endurance requirement (#17). The five new passes are separation, individual model speed, QPLMS restart, false-alert rate and the load comparison.

The [original audit](before.jsonl) and [current audit](../full/gate.jsonl) use the same 18 targets. A row can stay red even when all audio comes back. In particular, elapsed time, alarm energy and exact permission errors are independent checks. All scenes here are simulated. No one wore an earpiece during these measurements.

## Speech in a crowded room

The old live bank estimated both speech and other sounds. It gave [4.37 dB](../full/mlp.json) of speech SNR improvement over the input. The new controller uses [a dedicated speech estimate](../full/hybrid.json) alongside the other 19 tracks. It reached **7.09 dB** SNR improvement and **6.15 dB** SI-SNR improvement in the 200 fixed scenes. These are host estimates. QNX checks both candidates against the input ID, sequence and deadline. A late ambient bank cannot delay the speaker.

The [other 200 mixtures](../full/balanced_hybrid.json) reuse a small set of sources. Mean speech SI-SNR improvement there was **−11.50 dB**. That failure matters when judging how well the controls might generalize. The [guest mixer](../full/mixer.json) counts how often each path actually supplied audio.

## Inference deadlines

In the [standalone test](../full/benchmark.json) each model completed 100,000 timed steps after warm-up. BIG used two threads on cores 1–2 and SMALL used one on core 3. BIG p99 was **2.915 ms**, SMALL p99 **0.950 ms**. BIG still exceeded 6 ms on 22 steps. The second QNX guest and build VM were stopped for this test. The host also had unrelated activity.

An [earlier two-thread run](benchmark_build_vm_active.json) recorded a BIG p99 of **10.126 ms** with other workloads present, and an [older single-thread test](benchmark_before.json) recorded **6.946 ms**. These results vary with contention. The 3 ms pass applies only to the standalone run. The end-to-end stress test below uses separate timestamps and includes missing candidates.

## Alerts with both controls muted

The [original test](../../../core/validation/safety90/final_heldout.json) remains frozen. The new adapter looks for coherent harmonics or a smoothly changing pitch across short groups of frames. A provisional high tone opens the stereo path before the full smoke or CO pattern is known. The display calls that first cue a tone. It can still be wrong.

The [final positive set](82741/alarm_route.csv) tested wail, yelp, hi-lo, smoke and CO patterns at −10 to +10 dB. All 500 opened the room. **498** received the correct class. Correct-class p99 was **4.63 seconds**. Median change in full-event stereo RMS was **−0.42 dB**. **0/500** retained the entire input level. The measurement includes the beginning of each sound, removes the fixed alignment delay and keeps the −6 dBFS ceiling. No makeup boost is applied.

[One continuous hour](negative-82741.json) recorded zero openings, including provisional tones, over 600 six-second mixtures. This is a finite observation with reused backgrounds and generated sounds. It cannot establish a field rate. The detector hashes in the positive and negative files must match the code for the audit to pass. Earlier development mixes use seeds 16012 through 16018. An interrupted trial used the [intermediate filter](partial-ssh/confirmation.h) evaluated on [seed 79503](79503/alarm_route.json). After 488 logged requests, an SSH timeout closed that trial. Its raw files were archived locally and excluded from the final score. It predates the fast clean-sweep and pure smoke-tone fixes and the explicit open-handler check. The [new guest injection](siren.json) and short adapter regressions cover those changes separately. Never depend on this prototype to hear warnings.

## Scheduling and confinement

The [priority comparison](../full/load.json) runs the socket worker separately from the six-millisecond timer. The guest TCP/IP stack ran at priority 24 in every row and was restored afterward. With four priority-22 competitors, the longest round trip was 72.5 ms at FIFO 62 and 5.02 seconds at FIFO 10. The lower-priority control produced 256 transport drops. The [original](load_before.json) and [intermediate](load_split.json) measurements preserve implementation history. Some lighter tests missed deadlines. Passing the priority comparison does not guarantee continuous playback.

The [worker probes](../full/denials.json) show EPERM for attempts to open the output mix and horn setting for writing, create a socket and raise priority. QNX returned EACCES for the three additional direct memory operations. No errno is translated. The strict all-EPERM check still fails. See the [QNX shared memory reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/shm_open.html).

The real deployment delegates lifecycle to [QPLMS](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.plms/topic/config_plms.html). A separate observer publishes telemetry. The [restart probe](plms.json) checks the service PID, four withheld blocks, first on-time selection and boundary discontinuity. It compares the return edge against adjacent sample differences. This proxy cannot establish that a transition was inaudible. During a [heavily contended run](plms_contended.json) all twenty replacements initialized, but only fifteen returned to the main lane before the next kill. The [single-thread run](plms_single.json) provides an additional comparison.


## The 100-minute recording

The [new appliance](soak/boot.json) reached its first nonzero returned block in 7.64 seconds. The [audit](soak/endurance.json) joins 1,000,206 guest timestamps with 1,000,000 returned stereo blocks. There were 206 additional ticks while the guest held prior input. The stream had no missing sequence numbers, nonfinite samples, all-zero blocks, trace losses or transport drops. It used the main model 538,832 times, the backup 442,672 times and the room directly 18,496 times. [Delay by path](soak/timing.json) reports missing worker stamps separately. The detector had a stamp on every delivered block. Its guest arrival-to-ready p99 was 0.143 ms and maximum was 12.801 ms.

Of 2,200 initial fault requests, eight restart checks did not confirm a replacement and three pauses were interrupted. Eleven additional attempts during the same recording brought the confirmed totals to 1,000 kills and 1,000 pauses. The guest logged 1,003 successful kill signals. A counted kill requires both a signal for the prior PID and an observed replacement. [Every request](soak/attempts.jsonl) · [Guest signals](soak/signals.jsonl) · [Matched windows](soak/faults.csv)

There were **166** output intervals over 12 ms. **23** kill windows had at least one such interval. The slowest tick took 61.041 ms. Every three-second siren injection window contained a siren flag, but 19 already had an alert from the scene. These are overlapping observations, not 60 independent positive trials. The [trace viewer](../../../site/faults.html) keeps both recordings, including the first run’s 89 late crash windows. The host was shared with other workloads. No causal attribution to QNX alone is justified.

In the [separate host computation test](safety_timing.json), the detector took 4 µs at p99 and 687 µs at worst over a million calls with interactive thread priority. Maximum thread CPU time was 24.375 µs. Other [loaded](safety_timing_during_soak.json) and [pre-benchmark](safety_timing_before_bench.json) runs exceeded a millisecond of wall time. This is a sampled result, with no guarantee on scheduling latency.
