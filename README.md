# Earshot

> It can mute the world. It can't make you deaf to danger.

An open-source AI hearing aid on QNX 8.0, built for the **QNX Global Hackathon** (Devpost).
A 2026 University of Washington research model (Aurchestra) splits the sound around you into
one track per sound type every 6 ms. You choose what you hear. Three laws, enforced by QNX and plain
code rather than by the AI, keep you safe when the AI is wrong, late or dead.

The full build spec is [`docs/earshot-plan-v3.html`](docs/earshot-plan-v3.html). This README is the short version.

## The hackathon

- **Deadline: Tue Dec 15 2026, 2:00 PM EST (Wed Dec 16, 00:30 IST).** Internal target: submitted by **Tue Dec 15, 18:00 IST**.
- **Category:** Robotics & Medical. **Bonus:** Best use of QNX-specific technologies.
- **Judging:**
  - Stage 1 is pass/fail.
  - Stage 2 has four equally weighted criteria: Technological Implementation, Design, Potential Impact, and Innovation & AI Creativity.
  - Technological Implementation breaks ties.
  - Judges may not run the code, so the video and README must stand on their own.
- **Required for submission:**
  - A public GitHub repo with an open-source licence shown in About.
  - Build instructions naming the QNX version, target and toolchain.
  - A video under 3 minutes on YouTube showing it running on its target. QEMU is allowed.
  - The Devpost write-up.
- **Main rivals:**
  - Tidal (ventilator, the favourite)
  - Tether
  - Grabbit (real Pi 5 arm)
  - Robot head
  - Stillhand

## Constraints

- One person, demoing alone in one room, with $0.
- Hardware: an M4 MacBook Air (16 GB), a phone and boAt Bluetooth earbuds. No Raspberry Pi and no binaural mics.
- **Unlock:** [qnx-hvf](https://github.com/zzunkie/qnx-hvf) (tool and tests Apache-2.0; its patched QEMU is GPL-2.0-or-later) runs QNX 8.0 aarch64 under Apple's hypervisor at close to native speed. That makes the AI fast enough to run inside QNX on the Mac.
- **Audio:** the café is a simulated 3D scene, which stands in for binaural ear mics. Because no real sound reaches the ear first, Bluetooth delay doesn't cause an echo.

## Rules constraints (from docs/RULES_CHECK.md)

- **Measurements:** publish timing and fault results for Earshot's own code only. Never frame them as a benchmark of QNX itself or a comparison against other OSes; the QNX licence restricts that.
- **Scope:** Earshot is a research prototype run on simulated scenes, not a medical or safety device. This matters because the non-commercial licence restricts high-risk uses.
- **Video:** under 3:00, public on YouTube, in English. It must show the real QNX guest running live, not audio computed beforehand.
- **Repo:** public with the MIT licence detected. Pin model and asset revisions and hashes, and credit every dependency with its real licence.
- **Freeze:** tag the submitted commit, and keep the repo, assets and video available until Jan 29 2027, 17:00 EST.

## The three laws (the core of the entry)

1. **Never silent.** If the AI crashes or hangs, passthrough takes over within one 6 ms block. QPLMS restarts the AI.
2. **Never deaf to danger.** A non-AI siren and alarm detector at FIFO 63 forces dangerous sounds through.
3. **Never too loud.** A loudness limiter sits after the AI. secpol stops the AI from writing to the output.

## Architecture (inside QNX)

| Process | Job |
|---|---|
| `earshot-io` | Owns the 6 ms clock (FIFO 61) |
| `earshot-safety` | Detects alarms, no AI (FIFO 63) |
| `earshot-out` | Fallback ladder (big → small → raw), mixer, danger override, NAL-R fitting and compressor, limiter (FIFO 62) |
| `earshot-ai-big` / `earshot-ai-small` | Aurchestra on ONNX Runtime. Untrusted and boxed in by secpol |
| `earshot-ctl` | Resource manager at `/dev/earshot/*`, plus the phone web app |
| `earshot-trace` | tracelogger, slog2 and per-block JSONL |
| `earshot-chaos` | Fault injection: kills, hangs, CPU hogs, loudness attacks |

On the Mac, `earshot-world` provides the virtual scenes, the audio bridge, the hearing-loss simulator (Clarity MSBG) and HASPI scoring.

## Deliverables

- **Code:**
  - `qnx/`
  - `models/` (ONNX export and parity test)
  - `world/`
  - `phone/`
  - `gate/` (the 18 checks)
  - `site/` (the try-it page)
  - `Makefile`: `setup`, `demo` and `gate`, where gate ends with `PASS 18/18`
- **Docs:**
  - `README` with one heading per judging criterion
  - `BUILD`
  - `ASSETS`
  - `LIMITS`
  - `CREDITS`
  - `LICENSE` (MIT)
- **Video:** under 3 minutes, with the storyboard in the spec:
  - Empathy flip
  - Reality mixer
  - The three laws, live
  - Why QNX
  - `make gate` proof
  - Limits
- **Tiers:**
  - **Core** ships first and is a complete entry on its own.
  - **Edge** is what puts us above the field.
  - **Stretch** gets cut first.

## Status (Dec 11, 16:32)

- [x] Freed disk space (74 GB free)
- [x] Got the free non-commercial QNX SDP 8.0 licence (active on myQNX)
- [ ] Install SDP 8.0: the Mac installer only works for SDP 7.x. Plan: install Colima, then the Linux Software Center 2.0.4 CLI inside it, putting SDP 8.0 in `~/qnx800`
- [ ] Boot the QNX aarch64 image with qnx-hvf QEMU, then the first check: AI compute per block under 3 ms
- [ ] Open questions: iPhone or Android? Narration or captions?

## History

- **Ideas dropped:**
  - Captions that only hear your conversation.
  - "Still Here", a sonar breathing monitor (car version, then sleep version). Dropped for having no wow moment.
- **Corrections made along the way:**
  - The UW conversation and Look-Once-to-Hear weights aren't public, so the project switched to Aurchestra (MIT, weights on HuggingFace).
  - QNX 8.0 removed adaptive partitioning and deprecated HAM, so restarts use QPLMS.
  - The audio delay figure of 18.24 ms was corrected.

Source thread: T3 "Earshot QNX Hackathon Fit and Win Odds".
