# Earshot

**Turn down the room. Keep the conversation going when the AI stops.**

[Listen in your browser](https://vasubansal7576.github.io/earshot/site/) · [Replay a crash](https://vasubansal7576.github.io/earshot/site/#fault) · [Run your own clip](BUILD.md) · [Verify the evidence](docs/evidence/README.md)

In a noisy kitchen, turning up the volume also turns up the dishes. Earshot lets you bring up speech separately. The harder question is what happens to the next word when the AI crashes.

1. **How soon can they send for him?** Press **Play both** to hear a sentence twice at matched loudness. The opening uses a moderate hearing-loss simulation. Switch it off or compare fitting alone.
2. **Can you hear the handoff?** Watch the café replay. The main AI was stopped in QNX. A backup took over for 90 ms. Slow it down and inspect the [actual 6 ms blocks](docs/evidence/handoff.csv).
3. **Where did it fail?** Compare Kitchen 08 with Kitchen 26. Earshot scored above the original mix in 24 of 30 simulated scenes and below it in six. All are playable.

Earshot is an open hearing research prototype for engineers testing speech enhancement and failure recovery. It runs on QNX 8.0 inside QEMU. It has no clinical validation and cannot be used as a dependable warning system.

QNX Global Hackathon · Robotics & Medical · [Project story](docs/DEVPOST.md) · [Limitations](LIMITS.md) · [Credits and licences](CREDITS.md)

### Try this checkout

Launch [Listen.command](Listen.command) or run `make demo`. Playback starts only when you press play. Try **Voice focus** to switch between two overlapping readers. Choose **Mix the room** to bring the birds back in the park or remix any of the 30 scored scenes, or explore the [four-CPU crash timeline](site/trace.html). Use the local server for these new pages. The public demo can be an earlier revision.

With a [prepared QNX host](BUILD.md), run `make setup`, then `make phone` for the remote. [The codelab](docs/CODELAB.md) walks through stopping an actual worker. [Full results](docs/evidence/full/README.md) · [14 of 18 checks passed](docs/evidence/full/README.md#how-the-original-targets-scored)

### Two million blocks, including the misses

In the [latest 100-minute recording](docs/evidence/revision/soak/endurance.json), all **1,000,000** source blocks came back in order. None were entirely silent. The guest handled **1,000 confirmed kills** and **1,000 pauses**. The longest interval between output completions was **61.0 ms**, and 23 crash windows exceeded 12 ms. The [earlier recording](docs/evidence/full/endurance.json) had a 137.8 ms maximum and 89 affected windows. Host load varied, so this comparison cannot isolate the effect of one change.

[Explore both recordings](site/faults.html) · [Audit the latest faults](docs/evidence/revision/soak/faults.csv) · [Test methods and limits](docs/evidence/revision/README.md)

## Technological Implementation

The target is **QNX 8.0.0 aarch64le / QEMU virt**, in qnx-hvf QEMU/HVF on an **M4 MacBook Air**. The build uses **SDP 8.0**, Linux x86_64 tools in Colima/Rosetta, **qcc/GCC 12.2.0**, and official QNX **ONNX Runtime 1.24.4** packages. The pinned qnx-hvf checkout uses patched **QEMU 11.1.3**. Exact versions, baseline identities and commands: [BUILD](BUILD.md), [infra status](infra/STATUS.md), [HVF notes](infra/QNX_HVF_NOTES.md), [packages](models/qnx_ort/PACKAGES.md).

### Architecture: what runs on QNX

All process roles and scheduling values below are observed/documented in the [runtime report](qnx/REPORT.md), not inferred from a mock UI.

| Guest process | Implemented responsibility | Scheduling in the secure development profile |
|---|---|---|
| `earshot-io` | Separates socket service from the application clock | Timer FIFO 61, transport FIFO 30 |
| `earshot-safety` | Independent non-AI alarm-pattern detector | FIFO 63, core 0 |
| `earshot-out` | BIG → SMALL → RAW ladder, speech/residual mix, danger override, NAL-R fitting, compression and limiter | FIFO 62, core 0 |
| `earshot-ai-big` | Full speech model or guided TFMLPNet sound groups through guest ORT | FIFO 20, cores 1–2 |
| `earshot-ai-small` | Separate small/last fallback estimate | FIFO 21, core 3 |
| `earshot-supervisor` | Reports worker changes. QPLMS owns both real model processes | FIFO 15 |
| `earshot-ctl` | Real `/dev/earshot/*` resource manager, HTTP/WebSocket control, serves phone HTML | FIFO 10 |
| `earshot-trace` | Application JSONL/statistics and worker-result traces | FIFO 10 |
| `earshot-chaos` | Actual kill, hang, AI-core CPU storm, candidate spike and siren-audio injection | FIFO 10 |

QNX message passing, shared-memory rings, priorities, runmasks and resource-manager control separate output ownership from neural work. In the secure profile both AI workers enter `earshot_ai_t`; probes deny output write-open, sockets, privileged priority changes, root restoration and writable control remapping. Base services remain permissive development roles. Output denial also relies on DAC and mapping ownership. The current real deployment uses [QPLMS](qnx/workers.plms). The [restart test](docs/evidence/revision/plms.json) tracks process replacement, warm-up and the first selected block. Older recordings used a custom supervisor. [Secure status](qnx/SECURE_STATUS.md)

### What runs on the Mac

The Mac generates deterministic scenes with LibriSpeech speech, CIPIC spatialization, CC0 ambience and original synthesized music/alarms; bridges source/output audio over TCP; and plays or captures guest output. Offline Python tools export/check the model, illustrate hearing loss with Clarity MSBG and score outcomes with HASPI. The UI renders in the browser while commands and telemetry come from the guest. Use `make compare` for synchronized playback of the three recorded conditions from the phone. Live microphone audio has no MSBG simulation. [World](world/REPORT.md) · [Runtime](qnx/REPORT.md) · [Hearing tools](hearing/REPORT.md)

### Three design goals and measured evidence

| Design goal | Mechanism and evidence | Boundary of the claim |
|---|---|---|
| **Continuity** | The independent output process selects BIG → SMALL → RAW. The [latest run](docs/evidence/revision/soak/endurance.json) returned every source block. | 23 of 1,000 crash windows contained a gap over 12 ms. |
| **Alarm override** | A non-AI detector opens raw passthrough despite slider mute. The original detector identified **500/500** events, with **10 false episodes/hour**; the original guest siren flag took **510.025 ms**. [Core](core/REPORT.md) · [Guest](qnx/REPORT.md) | The [new detector](docs/evidence/revision/README.md) can still miss the onset. The full-event level test fails. Do not rely on this for warnings. [Core](core/REPORT.md) |
| **Digital peak ceiling** | Final digital limiter after fitting/mixing. An actual **+40 dB** AI-candidate spike produced peak **−6.00000049 dBFS** against a **−6 dBFS** ceiling. [Fault report](qnx/REPORT.md) | Digital sample ceiling only; no calibrated sound-pressure limit, ear protection or medical safety guarantee. |

The [new standalone model test](docs/evidence/full/benchmark.json) passed with a 2.92 ms BIG p99. [Under contention](docs/evidence/revision/benchmark_build_vm_active.json), that rose to 10.13 ms. The figures below describe older application runs. Shipping DSP delay is **174 samples**, about **10.9 ms**, before transport/device delay. BIG step p99 was **2.050715 ms** in a lower-load probe and **5.976563 ms** under observed host activity; the loaded café used fallback on **105/5,000 blocks (2.1%, calculated)**. [Capture/timing report](qnx/HASPI_CAPTURE_REPORT.md) · [Full limits](LIMITS.md)

## Design

The default uses speech plus a stereo remainder. A switch on the controller enables 20 sound controls. The smaller model supplies speech whenever the guided controls are active. QNX joins its output to on-time ambient estimates with the same sequence number. Late groups yield to speech alone or raw input. A separate QNX batch renderer produces all 20 estimates using the larger model. The browser remixes them instantly. Meters indicate estimate energy, which can include other sounds.

| Mode | Speech SNR gain | Speech SI-SNR gain | Use |
|---|---:|---:|---|
| [Speech](docs/evidence/full/separation.json) | +7.32 dB | +6.28 dB | Everyday demo and baseline |
| [Live sound controls](docs/evidence/full/hybrid.json) | +7.09 dB | +6.15 dB | Dedicated speech estimate plus guided ambient tracks |
| [Offline studio](docs/evidence/full/guided.json) | +6.72 dB | +5.68 dB | Explore individual sounds |

These are host model comparisons on the same 200 seeded scenes, before the guest mixer. Live timing is a [different test](docs/evidence/full/mixer.json). The phone preference check is uncalibrated. The optional [Clarity reference path](docs/evidence/full/clarity.json) was tested separately from the original fitting used in the listening room.

**Voice focus** takes a short sample of one reader. For a staged conversation, it can instead use the wearer's sample and back-and-forth turns to infer a partner. The Mac runs this part offline. QNX receives the untouched room and one candidate, then handles fallback, the alarm detector, fitting and the output ceiling. There is no gaze tracker. [Voice examples and limits](docs/evidence/full/README.md#which-person-is-speaking)

The [listening room](site/index.html) compares real guest captures. [The lab](site/lab.html) adds longer recordings, separate Mac reference stems and fault clips. [Listen.command](Listen.command) starts a loopback-only bridge for a recording of your own. The [example run](docs/evidence/kitchen-run.json) returned 1,000 blocks in order, with zero all-zero blocks.

The guest serves the controller at `http://127.0.0.1:7001` on the Mac. [Controller and terminal footage records](video/footage/MANIFEST.md) document real runs in a phone-sized desktop browser. The [phone report](phone/REPORT.md) also includes labelled mock tests. A physical phone, Bluetooth listening and acoustic delay remain unverified.

## Potential Impact

Earshot explores whether selective listening can remain inspectable when a learned separator fails. It provides a research environment for studying fallback, output ownership, alarm override and hearing-science evaluation together. Simulated scenes stand in for binaural ear microphones; the VM is not a hearing-aid chip or tested wearable. No clinical or acoustic benefit is established. [World scope](world/REPORT.md) · [LIMITS](LIMITS.md)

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

## Innovation & AI Creativity

Aurchestra is UW's research, credited with pinned code/weight identities in [CREDITS](CREDITS.md) and [PROVENANCE](models/PROVENANCE.md). Earshot's work is the integration: real guest inference, neural state/gain alignment, a separately owned output path, measured fallback, the non-AI detector, control surface and retained failure evidence. A portable C inference route is numerically checked, but official ORT is the selected guest route. [Models](models/REPORT.md) · [Runtime](qnx/REPORT.md)

The Mac in-distribution subset's selected causal speech result is **7.98 dB mean SI-SNRi**, with **3/24 mixtures negative**—below the paper's figure, and not independent speaker-level validation. Parity is separate from intelligibility. [Quality report](models/REPORT.md)

The [original plan](docs/earshot-plan-v3.html) sets targets. [The audit](docs/evidence/full/gate.jsonl) distinguishes measured outcomes from those goals. Original Earshot code uses the [MIT licence](LICENSE). See [credits](CREDITS.md) for dependencies, data, model weights and tools.
