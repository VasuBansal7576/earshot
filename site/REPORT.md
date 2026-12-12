# Earshot listening room

> **Earlier experiment.** This report describes the build and measurements at capture time. Use the [current results](../docs/evidence/field/RESULTS.md) and [current commands](../BUILD.md) for this version. Some local working files and superseded scripts are omitted from the release.

[Main page](index.html) · [Playback and trace provenance](../docs/evidence/README.md) · [Run a clip on QNX](../BUILD.md)

The listening room provides all 90 original and processed evaluation tracks, nine optional listening simulations, and one recorded crash replay. It includes a silent terminal video synchronized to the recorded output. The local bridge is an opt-in loopback service. GitHub Pages has no upload endpoint.

The earlier listening page remains available as the [audio lab](lab.html). The notes below document that lab before the listening room was added. File sizes and historical screenshots describe that revision.

## Audio lab archive

## Changes Made

1. **QNX & Law Audio (`site/audio/qnx/`, `site/audio/laws/`):**
   - Encoded all 6 QNX scenes (`cafe`, `home_alone`, `kitchen`, `park`, `street`, `talk_with_friend`) from `hearing/out/qnx/empathy/<scene>/` as 25 s (0–25 s), 44.1 kHz stereo MP3 at 96 kbps (`10 MB` total in `site/audio/qnx/`):
     - `c_mix_normal.mp3` (`mac-reference`, unaided simulated 3D mix)
     - `d_earshot_normal.mp3` (`qnx`, real QNX 8.0 Earshot output)
     - Level-matched MSBG pair (`a_unaided_msbg_matched.mp3`, `b_earshot_msbg_matched.mp3`) normalized via two-pass `loudnorm` to `-22.9` to `-23.9 LUFS` (labeled *"level-matched for listening (~−23 LUFS); MSBG hearing-loss simulation"*).
     - Natural-level MSBG pair (`a_unaided_msbg_natural.mp3`, `b_earshot_msbg_natural.mp3`) preserved behind a UI toggle to demonstrate the simulated loudness drop (~−45 to −60 dBFS).
   - Removed the redundant `site/audio/scenes/*_original.mp3` duplicates (`c_mix_normal.mp3` covers the unaided mix for all 6 QNX scenes).
   - Encoded real QNX Three Laws clips into `site/audio/laws/` (`480 KB` total, 96 kbps stereo): `law1_kill_ai.mp3` (first 15 s of `bridge/out/real-kills/out.wav`), `law2_siren_override.mp3` (`bridge/out/shipping-siren-isolated/out.wav`, 10.002 s), and `law3_loudness_attack.mp3` (`bridge/out/real-loud/out.wav`, 15.0 s).
   - Retained `site/audio/demos/` (`1.4 MB`) and `site/audio/empathy/` (`672 KB`) for the live two-stem `Voices` / `Everything else` mixer demos.

2. **Data Manifest & Schema (`site/data.json`, `site/DATA_SCHEMA.md`):**
   - Replaced all `"placeholder"` rows in `laws[]` and `numbers[]` with verified measurements, exact repo-relative `source` paths + JSON keys/table rows, and strict `"qnx"` provenance only for metrics measured directly on the QNX guest.
   - Added `haspiSummary` (HASPI v2, 0–1, CEC2 better-ear convention) from `hearing/out/qnx/summary.json` and `hearing/REPORT.md`, including eval set (`n = 30`, moderate: Earshot `0.627`, fitted RAW `0.517`, unaided `0.537`), paired diffs (`+0.111` vs RAW, `+0.090` vs unaided, honestly reporting Earshot worse on **6 of 30** scenes), and demo-set means per profile (`mild 0.904`, `moderate 0.834`, `sloping_hf 0.877`).
   - Kept `core/REPORT.md` held-out detector (`500/500`, `10 false alerts/hr`, `p99 5.0 µs`, `worst 28.0 µs` on M4) under `"mac-reference"`, while tagging QNX guest measurements (`20 SIGKILLs` median `122 ms` / max `129 ms` / `0` silent blocks; loudness peak `−6.0000005 dBFS`; siren injection `0.29–0.51 s` failing the 50 ms target; café `2` true episodes / `0` in siren-free control; BIG share `97.9%` host-loaded / `99.92%` low-load probe; BIG step p99 `2.05 ms` / `~6.0 ms` / isolated ORT `2.028 ms`; DSP latency `174` samples / `10.9 ms`; `secpol` `EPERM`/`EACCES` probes) as `"qnx"`.
   - Zero `"placeholder"` provenance entries remain in `site/data.json`. (Separated QNX `speech_only` stems are noted as unavailable because QNX guest captures recorded combined `out.wav` only.)

3. **Charts, Claims, Architecture Diagram & Limits (`site/lab.html`, `site/screens/`):**
   - Copied `output-rms.png`, `haspi-timing-diagnostics.png`, and `real-live.png` from `qnx/screens/` into `site/screens/` and embedded them in the Numbers section.
   - Updated the Listen player to default to `cafe` (`QNX 8.0`), support 4 modes (`Original`, `Earshot`, `Unaided + loss`, `Earshot + loss`) plus the `Level-matched (−23 LUFS)` / `Natural MSBG (−47 dB)` toggle, and clearly label real QNX outputs vs. simulated Clarity MSBG hearing loss.
   - Updated the inline SVG diagram: replaced `QPLMS` with `waitpid`, replaced `tracelogger · slog2 · JSONL` with `trace ring · JSONL`, and replaced `Earbuds / real mic input` with `WAV capture (no playback in tests)`.
   - Added the **Limits** section linking to `../LIMITS.md` and explicitly disclosing the missed 50 ms siren target (`0.29–0.51 s`), 6/30 HASPI worse-than-unaided scenes, simulated scenes/MSBG caveats, and QNX confinement/measurement boundaries.

---

## Verification Results (Observed)

Served `site/` over HTTP (`127.0.0.1`) and verified in headless Google Chrome (`--headless=new --mute-audio --autoplay-policy=no-user-gesture-required`):
- **Console & network:** `0` console errors, `0` failed requests.
- **Audio elements & Web Audio decoding:** All 3 `<audio>` law clips reached `readyState = 4` (`duration` `15 s`, `10.002 s`, `15 s`, `error: null`); all 6 QNX scenes (36 MP3s) and `01_office` (3 MP3s + client-side residual buffer) decoded cleanly (`Decoded`, `AudioContext.state = "running"`).
- **Responsive layout:**
  - Desktop `1440×900`: `scrollWidth = 1440`, `innerWidth = 1440`.
  - Mobile `390×844`: `scrollWidth = 390`, `innerWidth = 390`.
- **Screenshots in `site/screens/`:** `desktop_top.png`, `desktop_listen.png`, `desktop_laws.png`, `desktop_numbers.png`, `desktop_charts.png`, `desktop_low.png`, `desktop_limits.png`, `mobile_top.png`, `mobile_listen.png`, `mobile_numbers.png`, `mobile_low.png`.
