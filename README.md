# Earshot

Earshot is an open-source AI hearing-aid **research prototype**: turn voices up and the surrounding mix down, then watch what happens when the AI is late, crashes or produces an excessive signal. UW's Aurchestra model runs **inside QNX 8.0** in **6 ms blocks**, alongside an independent detector, a fallback mixer and a digital limiter. The input is a simulated binaural scene; this is not a medical device or a claim of clinical benefit. [Model contract](models/REPORT.md) · [Guest execution](qnx/REPORT.md)

Built as a solo QNX Global Hackathon entry in **Robotics & Medical**, with the **Best use of QNX-specific technologies** bonus in view. The headings use the exact [judging criterion names](docs/RULES_CHECK.md). [Build and run](BUILD.md) · [Limitations](LIMITS.md) · [Credits and licences](CREDITS.md) · [Devpost draft](docs/DEVPOST.md)

## Technological Implementation

The target is **QNX 8.0.0 aarch64le / QEMU virt**, in qnx-hvf QEMU/HVF on an **M4 MacBook Air**. The build uses **SDP 8.0**, Linux x86_64 tools in Colima/Rosetta, **qcc/GCC 12.2.0**, and official QNX **ONNX Runtime 1.24.4** packages. The pinned qnx-hvf checkout uses patched **QEMU 11.1.3**. Exact versions, baseline identities and commands: [BUILD](BUILD.md), [infra status](infra/STATUS.md), [HVF notes](infra/QNX_HVF_NOTES.md), [packages](models/qnx_ort/PACKAGES.md).

### Architecture: what runs on QNX

All process roles and scheduling values below are observed/documented in the [runtime report](qnx/REPORT.md), not inferred from a mock UI.

| Guest process | Implemented responsibility | Scheduling in the secure development profile |
|---|---|---|
| `earshot-io` | Publishes source blocks and drives the application clock | FIFO 61, core 0 |
| `earshot-safety` | Independent non-AI alarm-pattern detector | FIFO 63, core 0 |
| `earshot-out` | BIG → SMALL → RAW ladder, speech/residual mix, danger override, NAL-R fitting, compression and limiter | FIFO 62, core 0 |
| `earshot-ai-big` | Aurchestra big/last speech estimate through real ORT | FIFO 20, cores 1–2 |
| `earshot-ai-small` | Separate small/last fallback estimate | FIFO 21, core 3 |
| `earshot-supervisor` | Custom `waitpid` restart loop, one per AI worker | FIFO 15 |
| `earshot-ctl` | Real `/dev/earshot/*` resource manager, HTTP/WebSocket control, serves phone HTML | FIFO 10 |
| `earshot-trace` | Application JSONL/statistics and worker-result traces | FIFO 10 |
| `earshot-chaos` | Actual kill, hang, AI-core CPU storm, candidate spike and siren-audio injection | FIFO 10 |

QNX message passing, shared-memory rings, priorities, runmasks and resource-manager control separate output ownership from neural work. In the secure profile both AI workers enter `earshot_ai_t`; probes deny output write-open, sockets, privileged priority changes, root restoration and writable control remapping. Base services remain permissive development roles. Output denial also relies on DAC and mapping ownership. Restarts use the custom supervisor: **QPLMS is not used**, and SLM's presence is not a supervision result. [Secure status](qnx/SECURE_STATUS.md)

### What runs on the Mac

The Mac generates deterministic scenes with LibriSpeech speech, CIPIC spatialization, CC0 ambience and original synthesized music/alarms; bridges source/output audio over TCP; and plays or captures guest output. Offline Python tools export/check the model, illustrate hearing loss with Clarity MSBG and score outcomes with HASPI. The UI renders in the browser while commands and telemetry come from the guest. Live bridge empathy commands store mode only; they do not run MSBG. [World](world/REPORT.md) · [Runtime](qnx/REPORT.md) · [Hearing tools](hearing/REPORT.md)

### The three laws: goals and measured evidence

| Design goal | Mechanism and evidence | Boundary of the claim |
|---|---|---|
| **Never silent** | Independent output and BIG → SMALL → RAW selection. A real-AI run survived **20 kills**, with **zero exact-zero output blocks** and all replacements initialized. [Fault report](qnx/REPORT.md) | Recorded pre-retune-detector fault run; unchanged pipeline, not universal continuity. An all-core CPU storm starved the network bridge. |
| **Never deaf to danger** | A non-AI detector opens raw passthrough despite slider mute. Shipping host holdout detected **500/500** events, with **10 false episodes/hour**; shipping guest siren flag took **510.025 ms**. [Core](core/REPORT.md) · [Guest](qnx/REPORT.md) | The **50 ms** target fails. Held-out yelp p99 is **4.267 s**, CO p99 **6.516 s**; repeated finite backgrounds limit the hourly estimate. [Core](core/REPORT.md) |
| **Never too loud** | Final digital limiter after fitting/mixing. An actual **+40 dB** AI-candidate spike produced peak **−6.00000049 dBFS** against a **−6 dBFS** ceiling. [Fault report](qnx/REPORT.md) | Digital sample ceiling only; no calibrated sound-pressure limit, ear protection or medical safety guarantee. |

These measure **Earshot's application**, not QNX or competing OSes. Shipping DSP delay is **174 samples**, about **10.9 ms**, before transport/device delay. BIG step p99 was **2.050715 ms** in a lower-load probe and **5.976563 ms** under observed host activity; the loaded café used fallback on **105/5,000 blocks (2.1%, calculated)**. [Capture/timing report](qnx/HASPI_CAPTURE_REPORT.md) · [Full limits](LIMITS.md)

## Design

The flow is a scene, a voice/residual mix, a fitting profile, live meters and inspectable fault controls. The model produces a mono speech estimate, not a reliable track for every sound type; the residual retains stereo content. The phone layout includes Mix, Laws, Timing, Chaos and Fit views. [Model behavior](models/REPORT.md) · [Phone report](phone/REPORT.md)

The real controller was observed live at `http://127.0.0.1:7001` on the Mac. The phone report's screenshots/tests use a labelled mock; actual guest UI evidence is in [qnx/REPORT](qnx/REPORT.md). Physical-phone networking and Bluetooth listening need validation. The [static try-it page](site/index.html) offers **Mac-reference** comparisons and original scenes; guest alternatives remain pending in [site/data.json](site/data.json).

The video is a draft with Kokoro narration, placeholder cards and offline office-demo audio. It does not yet show live guest execution. [Video report](video/REPORT.md) · [Audio credits](CREDITS.md)

## Potential Impact

Earshot explores whether selective listening can remain inspectable when a learned separator fails. It provides a research environment for studying fallback, output ownership, alarm override and hearing-science evaluation together. Simulated scenes stand in for binaural ear microphones; the VM is not a hearing-aid chip or tested wearable. No clinical or acoustic benefit is established. [World scope](world/REPORT.md) · [LIMITS](LIMITS.md)

Shipping evaluation: **n=30 simulated scenes, moderate listener L0004**. HASPI v2 better-ear, CEC2 convention: dry anechoic reference, audiogram inside HASPI; an objective estimate, **not a listening test**. All values below come from the [shipping summary](hearing/out/qnx/summary.json), [per-scene scores](hearing/out/qnx/scores.csv) and [QNX scoring report](hearing/REPORT.md#qnx-outputs).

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

Earshot was worse on **2/30 scenes versus fitted RAW** and **6/30 versus unaided**. Both Earshot paired-mean CIs exclude zero; **fitting alone did not beat unaided**, and its CI includes zero. [shipping summary](hearing/out/qnx/summary.json) · [per-scene scores](hearing/out/qnx/scores.csv)

Demo Earshot means: **mild 0.9036**, **moderate 0.8344**, **sloping_hf 0.8767**, each **n=6**. These demos have **no RAW or unaided baseline**; they do not establish improvement and cannot be compared directly with the different eval scenes. [shipping summary](hearing/out/qnx/summary.json)

Point estimates are truncated downward and CI bounds expanded outward to four decimal places. These are finite simulated-scene results, not clinical evidence. [QNX scoring report](hearing/REPORT.md#qnx-outputs)

Submission operations remain **TBD**: final public YouTube link, frozen submission revision and complete gate result. The [rules check](docs/RULES_CHECK.md) records the deadline as **Tuesday December 15, 2026, 14:00 EST / Wednesday December 16, 00:30 IST**; the final English public video must be **under 3:00**. Keep submitted sources/assets/testing instructions and video accessible through **January 29, 2027, 17:00 EST**. Root `make setup/demo/gate` and its planned pass count are not completed evidence; use the component commands in [BUILD](BUILD.md).

## Innovation & AI Creativity

Aurchestra is UW's research, credited with pinned code/weight identities in [CREDITS](CREDITS.md) and [PROVENANCE](models/PROVENANCE.md). Earshot's work is the integration: real guest inference, neural state/gain alignment, a separately owned output path, measured fallback, the non-AI detector, control surface and retained failure evidence. A portable C inference route is numerically checked, but official ORT is the selected guest route. [Models](models/REPORT.md) · [Runtime](qnx/REPORT.md)

The Mac in-distribution subset's selected causal speech result is **7.98 dB mean SI-SNRi**, with **3/24 mixtures negative**—below the paper's figure, and not independent speaker-level validation. Parity is separate from intelligibility. [Quality report](models/REPORT.md)

The earlier [build plan](docs/earshot-plan-v3.html) preserves design history, including abandoned conversation-model ideas. Current reports and [LIMITS](LIMITS.md) take precedence over its promises: custom supervision replaces QPLMS, and measured DSP delay replaces earlier estimates. Original Earshot code is [MIT](LICENSE); qnx-hvf's tool/tests are Apache-licensed while its QEMU changes are GPL-licensed. Model, voice, data and package rights remain separately attributed in [CREDITS](CREDITS.md).
