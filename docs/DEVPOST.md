# Earshot — Devpost submission draft

**Submission name:** Earshot  
**Tagline:** Selective listening with an inspectable fallback when the AI is wrong, late or gone.  
**Entrant:** Solo; written in my voice.  
**Category:** Robotics & Medical. **Bonus:** Best use of QNX-specific technologies. [Rules/category reference](RULES_CHECK.md)  
**Repository:** [Earshot](https://github.com/VasuBansal7576/earshot)  
**Testing/build instructions:** [BUILD](../BUILD.md)  
**Public YouTube demo:** TBD. **Submitted revision:** TBD. This is draft copy, not a completed submission.

## Potential Impact

### Inspiration

I wanted selective listening to remain inspectable when a neural model fails. Earshot explores that failure case: an open-source hearing-aid research prototype on simulated binaural scenes, not a medical device or a dependable alarm. [Scope and evidence](../qnx/REPORT.md)

### What's next

I need to improve detector tail latency, test independent recordings and speakers, and validate physical audio transport before considering a wearable target. The objective scores below do not establish listener benefit. [Limits](../LIMITS.md)

## Design

### What it does

I can mix speech and residual, select fitting, inspect guest telemetry and trigger real faults. Empathy mode stores state; the bridge does not simulate hearing loss. The listening page labels offline Mac references. [Runtime](../qnx/REPORT.md) · [Site](../site/REPORT.md)

“Never silent,” “Never deaf to danger” and “Never too loud” mean fallback, independent detection and digital limiting. They are bounded goals, not safety guarantees or calibrated acoustic limits. [Mechanisms and limits](../LIMITS.md)

## Technological Implementation

### How we built it

I run UW Aurchestra inside **QNX 8.0.0 aarch64le**, in qnx-hvf QEMU/HVF on an **M4 MacBook Air**. The build uses **SDP 8.0**, **qcc/GCC 12.2.0** in a Colima x86_64 container, and official QNX **ONNX Runtime 1.24.4** packages. The application processes **6 ms** blocks. The Mac generates scenes and bridges audio; neural inference, detection, mixing, fitting and limiting run in the guest. [Build identities](../BUILD.md) · [Guest implementation](../qnx/REPORT.md)

I separated input, detection, output, AI and control into processes connected through shared memory and QNX messaging. A real resource manager exposes controls. Explicit priorities/runmasks separate output from neural work, while the secure development profile confines AI roles. A small custom supervisor restarts workers; I do not use QPLMS. The base system remains permissive for development. [Security and supervision](../qnx/SECURE_STATUS.md)

### Challenges

The honest failures shaped the design. An early gain-feedback bug faded output toward silence; corrected runs retain independent near-silence diagnostics. An all-core CPU storm starved the network bridge, so the normal demo storm is scoped to AI cores. Siren flag latency on the shipping guest was **510.025 ms**, missing the original **50 ms** target. [Runtime failures](../qnx/REPORT.md)

The frozen detector recognized **500/500** simulated held-out events but produced **10 false alert episodes/hour** on repeated finite backgrounds. Yelp p99 was **4.267 s**, and CO p99 **6.516 s**. Those are open limitations, not results I can call fast emergency detection. [Detector report](../core/REPORT.md)

### Accomplishments

My real QNX AI fault run survived **20 kills** with **zero exact-zero output blocks**; a **+40 dB** candidate spike stayed below **−6 dBFS**. These fault results predate detector retuning. In captured guest outputs, the paired HASPI mean gain was **+0.1107 over fitted RAW** and **+0.0904 over unaided**, with both CIs excluding zero. [Guest evidence](../qnx/REPORT.md) · [Shipping scores](../hearing/out/qnx/summary.json)

Shipping evaluation: **n=30 simulated scenes, moderate listener L0004**. HASPI v2 better-ear, CEC2 convention: dry anechoic reference, audiogram inside HASPI; an objective estimate, **not a listening test**. All values below come from the [shipping summary](../hearing/out/qnx/summary.json), [per-scene scores](../hearing/out/qnx/scores.csv) and [QNX scoring report](../hearing/REPORT.md#qnx-outputs).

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

Earshot was worse on **2/30 scenes versus fitted RAW** and **6/30 versus unaided**. Both Earshot paired-mean CIs exclude zero; **fitting alone did not beat unaided**, and its CI includes zero. [shipping summary](../hearing/out/qnx/summary.json) · [per-scene scores](../hearing/out/qnx/scores.csv)

Demo Earshot means: **mild 0.9036**, **moderate 0.8344**, **sloping_hf 0.8767**, each **n=6**. These demos have **no RAW or unaided baseline**; they do not establish improvement and cannot be compared directly with the different eval scenes. [shipping summary](../hearing/out/qnx/summary.json)

Point estimates are truncated downward and CI bounds expanded outward to four decimal places. These are finite simulated-scene results, not clinical evidence. [QNX scoring report](../hearing/REPORT.md#qnx-outputs)

Shipping DSP delay is **174 samples**, about **10.9 ms**, before transport/device delay. BIG step p99 was **2.050715 ms** in a lower-load probe and **5.976563 ms** under observed host activity. These measure Earshot, not QNX or another OS. [Diagnostics](../qnx/HASPI_CAPTURE_REPORT.md)

## Innovation & AI Creativity

### What we learned

I learned that numerical parity, fast inference and useful hearing outcomes are different questions. The selected causal Mac quality result was **7.98 dB** mean speech SI-SNRi, with **3/24** mixtures negative, below the paper's figure. My contribution is the inspectable integration around upstream research: state/gain alignment, independent output ownership, fallback and retained failure evidence. I did not train Aurchestra or establish clinical benefit. [Quality evidence](../models/REPORT.md)

### Built with

QNX SDP, qnx-hvf/QEMU, C, Python, ONNX Runtime, UW Aurchestra, Clarity/pyclarity, LibriSpeech, CIPIC HRTFs, Freesound, Web Audio, HTTP/WebSocket and Kokoro narration. qnx-hvf's tool and tests are Apache-licensed; its QEMU patches are GPL-licensed. Data and model rights remain separate. [Full credits](../CREDITS.md)
