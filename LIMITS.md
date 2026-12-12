# Earshot limitations

Earshot is an open-source AI hearing-aid **research prototype**, not a medical device, certified alarm system or hearing-protection product. It has no clinical, subjective-listening or calibrated acoustic safety validation. Measurements below describe Earshot's own code and transport, not QNX benchmarks or OS comparisons ([rules check](docs/RULES_CHECK.md), [runtime report](qnx/REPORT.md)).

## Test environment and latency

- Scenes are simulated binaural mixtures made from recorded speech, environmental assets, generated alarms and HRTFs. They are not recordings from ear microphones. The optional Mac microphone path duplicates mono and lacks scene ground truth ([world report](world/REPORT.md), [QNX build notes](qnx/BUILD.md)).
- The target is QNX 8.0.0 aarch64le in qnx-hvf QEMU/HVF on an M4 MacBook Air, not a hearing-aid chip. SDP 8.0/GCC 12.2.0 and the official QNX ONNX Runtime 1.24.4 route are documented in [BUILD](BUILD.md), [infra status](infra/STATUS.md) and [model report](models/REPORT.md). These results do not predict another physical device.
- The block period is 6 ms at 16,000 Hz, not end-to-end latency. The shipping DSP path has **174 samples** of alignment/filter delay: 64 model/raw alignment plus 110 samples of group delay from the 221-tap FIR. That is **10.875 ms (about 10.9 ms)**, calculated from the measured sample count and sample rate; network, buffering, device and Bluetooth delays are additional ([impulse calibration](qnx/HASPI_CAPTURE_REPORT.md), [sample-rate contract](models/REPORT.md)). Earlier stub transport medians are not acoustic latency measurements ([runtime report](qnx/REPORT.md)).

## The danger detector misses latency goals

The three laws are design goals with bounded evidence, not unconditional guarantees. Guest siren onset-to-flag observations span **287.869 ms** in an earlier isolated run to **510.025 ms** in the shipping retuned run, approximately **0.29–0.51 s**. The shipping onset has uncertainty of one **6 ms** block. These are different phases/state conditions, not a controlled speed comparison. The original **50 ms** target remains unmet ([QNX report](qnx/REPORT.md)).

The final frozen host detector evaluation detected **500/500** simulated events within **10 s** observation windows; its per-class p99 latencies remain substantial ([core report](core/REPORT.md)):

| Class | Held-out p99 latency, seconds |
|---|---:|
| Wail siren | 3.074 |
| Yelp siren | 4.267 |
| Hi-lo siren | 3.517 |
| Smoke/T3 | 2.243 |
| CO/T4 | 6.516 |

Every table value comes from the shipping-detector table in [core/REPORT](core/REPORT.md); the CO case is longer than a casual “about 6.5 s” description suggests. The observed false-alert count was **10 episodes/hour**, on playback containing only **396 unique seconds** repeated/cropped into an hour. This is a scene/seed holdout sharing source recordings, HRTFs and synthesis family, reused across project rounds, not a pristine emergency corpus or a guaranteed future alert rate. Development CO misses remain in that report. The measured detector-call duration is distinct from time required to recognize an alarm pattern.

## Host contention and fault handling

The [first long run](docs/evidence/full/README.md#first-recording-of-one-million-source-blocks) returned every source block while missing deadlines. The 137.826 ms worst interval cannot be heard directly in a WAV that stores consecutive source blocks. There were 3,766 completions reusing prior input. A later logger fix and new optional controls were outside the tested appliance image. The [latest QPLMS run](docs/evidence/revision/soak/endurance.json) still had 166 intervals over 12 ms. Its longest gap was 61.041 ms. The shorter runs below establish separate historical baselines.

BIG worker `ai_step` wall-time p99 was **2.050715 ms** in a separate lower-load café probe and **5.976563 ms** under the canonical run's observed host activity. Even the lower-load probe was flagged for suspected contention; neither establishes a quiet-machine guarantee. Under load the ladder selected **39 RAW + 66 SMALL + 4,895 BIG** blocks: **105/5,000 = 2.1%** fallbacks, calculated from those counts. Wall time includes preemption and ORT waits; source-to-ready p99 was **7.013854 ms** in that run. These traces do not isolate a causal host/guest scheduling explanation ([capture diagnostics](qnx/HASPI_CAPTURE_REPORT.md)).

The earlier all-core CPU storm starved the guest network bridge: a nominal **15 s** capture took **18.38 s**, with **554 held blocks**, despite continued guest output processing. The phone storm was narrowed to AI cores. All-core transport continuity remains unproven ([QNX report](qnx/REPORT.md)).

The real-AI kill run returned **zero exact-zero output blocks** across **20 kills**, with all replacements initialized. This bounds that recorded run; it does not establish universal continuity. Those fault runs used the pre-retune detector; the pipeline was unchanged, and they are not shipping-detector fault retests ([QNX report](qnx/REPORT.md)).

## AI and hearing outcomes

The Mac training-recipe-matched subset's selected causal big/last setting achieved mean speech SI-SNRi **7.98 dB** across **24 mixtures**; **3/24** were negative, minimum **−8.97 dB**. This is below the paper's reported figure, not a reproduction of the paper benchmark. The selected row followed comparisons on that subset, and its repeated short speech source does not represent independent speakers. The stronger offline RMS row uses future samples and is not the streaming result ([model report](models/REPORT.md)).

The selected model estimates mono speech, duplicated for playback; extracted speech does not preserve binaural localization. The mixer retains a stereo residual, but imperfect estimates do not establish exact per-source attenuation. Aurchestra is upstream work, not an Earshot-trained model ([model report](models/REPORT.md), [provenance](models/PROVENANCE.md)).

Strict ORT recurrent-state tolerance failures are retained. A separate continuous audio-trajectory check passed on the tested stream; it does not prove arbitrary-length equivalence or turn numerical parity into hearing benefit ([model report](models/REPORT.md)).

Shipping evaluation: **n=30 simulated scenes, moderate listener L0004**. HASPI v2 better-ear, CEC2 convention: dry anechoic reference, audiogram inside HASPI; an objective estimate, **not a listening test**. All values below come from the [shipping summary](docs/evidence/summary.json), [per-scene scores](docs/evidence/scores.csv) and [QNX scoring report](hearing/REPORT.md#qnx-outputs).

| Evaluation condition | Mean HASPI | 95% bootstrap CI of mean |
|---|---:|---|
| Earshot (AI on) | 0.6274 | [0.5113, 0.7388] |
| Fitted RAW (no AI) | 0.5166 | [0.4056, 0.6275] |
| Unaided mix | 0.5370 | [0.4416, 0.6339] |

| Paired comparison | Mean difference | 95% bootstrap CI of difference |
|---|---:|---|
| Earshot − fitted RAW | +0.1107 | [0.0575, 0.1663] |
| Earshot − unaided | +0.0904 | [0.0361, 0.1492] |
| Fitted RAW − unaided | -0.0204 | [-0.0557, 0.0159] |

Earshot was worse on **2/30 scenes versus fitted RAW** and **6/30 versus unaided**. Both Earshot paired-mean CIs exclude zero; **fitting alone did not beat unaided**, and its CI includes zero. [shipping summary](docs/evidence/summary.json) · [per-scene scores](docs/evidence/scores.csv)

In a [second test](docs/evidence/full/profiles.csv) each of six 30-second recordings was scored with three hearing profiles. Mean HASPI changes were **+0.066 mild**, **+0.112 moderate** and **+0.141 sloping high-frequency**. Seventeen of 18 pairs improved. The moderate café result fell by 0.118. These recordings come from a different experiment and are excluded from the 30-scene averages.

Point estimates are truncated downward and CI bounds expanded outward to four decimal places. These are finite simulated-scene results, not clinical evidence. [QNX scoring report](hearing/REPORT.md#qnx-outputs)

The scenes are not an independent held-out listening population. Capture contention flags remain in the evidence, and no sensitivity analysis excluding flagged captures was run. Earlier mix-as-processed smoke tests are not final-chain results. The shipping output already includes fitting/compression; scoring does not apply them again. MSBG is illustration only and is not scored. [QNX scoring report](hearing/REPORT.md#qnx-outputs)

## Scope still open

The current real deployment uses [QPLMS](qnx/workers.plms). Stub and delay-injection runs use the earlier waitpid loop. An initialized replacement can still miss a deadline. Secure AI-role probes establish specific denials; base/SSH roles remain permissive development roles, and standard-image tests lacked equivalent confinement ([secure status](qnx/SECURE_STATUS.md)).

The live bridge does not apply MSBG empathy audio. Physical-phone networking, Bluetooth selection, microphone permissions, acoustic latency and human listening remain unverified. The [listening room](site/index.html) uses recorded guest results and offline illustration. The [audio lab](site/lab.html) also includes separately labelled Mac references. The local bridge supports short file input with an existing guest. Processing is paced by the guest and the browser receives the completed recording. This does not establish live acoustic latency. [Capture details](docs/evidence/README.md)

Root setup, demo and evidence checks run on the prepared development Mac. A clean second machine, a physical sound device inside QNX, earbud delay, a completed user study and public submission are outside the evidence. The phone remote uses a temporary secret link on a trusted LAN with no transport encryption. Close it after use.

## Additional experiments

The original [muted output test](docs/evidence/full/alarm_route.json) measured RMS over active alarm samples in 500 new synthetic scenes. All 500 triggered, yet none kept full input level over the entire event. A detector can react after the last beep. Monitored room audio still passes through a digital ceiling. The optional horn mode has no validated sensitivity or specificity. Never rely on this prototype for warnings or hearing protection.

The [revised tests](docs/evidence/revision/README.md) cover a second detector and a separate speech estimate for the live guided mode. The 200-scene host score excludes fallback and timing losses. The browser studio uses saved QNX estimates with a local browser mixer outside the live safety path. Individual estimates can leak, miss a class or contain a different sound. SNR alone can reward returning very little energy, so the [measurements](docs/evidence/full/README.md) include scale-invariant scores.

Voice identification is offline. It compares speaker embeddings and can reject uncertain matches. The automatic version needs separated turns and pauses. It can be wrong in noisy or crowded rooms. The application does not infer a listener's gaze or follow a moving person. Microphone and enrollment data require permission from those recorded.

The optional reference fitting mode compares a 16 kHz Clarity configuration at six frequencies for three built-in profiles. Earlier listening results use the original compressor. A gain prescription or a phone preference setting cannot establish an individual hearing threshold or a safe physical sound level.

## Report discrepancies and historical results

- **Supervision and controller priority:** the [phone mock report](phone/REPORT.md) says QPLMS restarted AI; the [lab](site/lab.html) uses the integrated architecture. The [earlier guest run](qnx/REPORT.md) used the custom supervisor and controller **FIFO 10**. See the [QPLMS run](docs/evidence/revision/plms.json) for current evidence. Mock events are not runtime proof.
- **Filter/startup accounting:** [shipping captures](qnx/HASPI_CAPTURE_REPORT.md) explicitly correct older **129-tap** prose to **221 taps**, and the historical **128-frame** startup label to the diagnostic's actual **192 frames**. The measured delay is **174 samples**; startup exclusion and algorithmic delay are different quantities.
- **Siren observations:** earlier **287.869 ms** and **504.220 ms** observations differ from the shipping **510.025 ms** result in [qnx/REPORT](qnx/REPORT.md). Phases/state conditions and detector revisions differ; all miss the target, and no controlled before/after improvement is established.
- **Model timing/validation:** standalone guest ORT BIG p99 **2.028000 ms** in [models/REPORT](models/REPORT.md) differs from integrated worker p99 **2.050715 ms** and **5.976563 ms** in [capture diagnostics](qnx/HASPI_CAPTURE_REPORT.md). Their measured boundaries/workloads differ. Earlier model prose saying last-checkpoint ONNX/QNX validation is pending is superseded by the report's final QNX section, which preserves strict state failures and the separate audio acceptance.
- **Hearing references:** [hearing/REPORT](hearing/REPORT.md) says only a wet target exists and evaluates a pre-aid processed signal; [world/REPORT](world/REPORT.md) now supplies a dry stem, and [score_qnx.py](hearing/score_qnx.py) scores the already-fitted guest output. The older smoke-test values cannot replace the shipping scores in its newer QNX outputs section. The hearing report also describes its fixture as IDs **L0001–L0083** while selecting **L0091** for mild; [profiles.json](hearing/profiles.json) records that selected ID, but the fixture-range description needs reconciliation.
- **Setup/security chronology:** historical “not installed/not booted” sections in [infra/STATUS](infra/STATUS.md) are superseded by its successful installation/boot section. The historical blocker in [SECURE_STATUS](qnx/SECURE_STATUS.md) is superseded by its verified secure-profile section. Preserve their chronology rather than reporting the old blockers as the current state.
