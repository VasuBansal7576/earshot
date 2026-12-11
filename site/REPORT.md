# Earshot Static Try-It Site — Report

## Summary

Built the static GitHub Pages site in `/Users/vasu/Desktop/Earshot/site/` with zero frameworks, zero external requests, and no build step, reusing the dark/teal/amber visual language of [`phone/index.html`](/Users/vasu/Desktop/Earshot/phone/index.html). Total directory size is **6.4 MB** (`4.5 MB` audio, `1.8 MB` verification screenshots, `74 KB` HTML, `25 KB` JSON, `6.6 KB` schema docs), well under the 25 MB budget. No commits were made, and no files outside `site/` were created or modified.

---

## Deliverables

- [`site/index.html`](/Users/vasu/Desktop/Earshot/site/index.html) — Self-contained responsive static page with all six sections:
  1. **Hero**: `"Earshot: it can mute the world. It can't make you deaf to danger."` + one-sentence research-prototype / non-medical-device disclosure.
  2. **Listen**:
     - Scene picker with all 6 target QNX scenes (`Café`, `Talk with friend`, `Street`, `Kitchen`, `Park`, `Home alone`) plus 4 Mac-reference demos ready to audition immediately (`Office (Mac ref)`, `Street (Mac ref)`, `Applause (Mac ref)`, `MSBG Empathy ref`).
     - Shared-timeline **Web Audio API** A/B/C player (`Original` / `Earshot` / `Earshot + hearing loss`) that starts all pre-decoded `AudioBufferSourceNode`s simultaneously on the same `AudioContext` clock and crossfades `GainNode` branches over 15 ms time constant so playback position never drifts when switching modes.
     - Live client-side two-stem mixer (**Voices** and **Everything else**, `-60` to `+12 dB`) computing `residual[i] = original[i] - speech[i]` directly from pre-decoded stereo `AudioBuffer`s.
  3. **The three laws**: Three cards (`Never silent / Kill the AI`, `Never deaf to danger / Siren override`, `Never too loud / Loudness attack`) rendered from `data.json`, showing measured numbers with repo source links and clip slots tagged `pending QNX run` until live QNX chaos clips are added.
  4. **Numbers**: Filterable table (`All` / `QNX 8.0` / `Mac ref` / `Pending QNX run`) populated from `data.json` with clickable repo source links; collapses cleanly to stacked cards on phone widths. Timing rows explicitly state that measurements cover Earshot's own code only, never QNX OS benchmarks or cross-OS comparisons.
  5. **How it works**: Dark-themed inline SVG architecture diagram showing `earshot-world` (Mac), `earshot-io` (FIFO 61, core 0), `earshot-safety` (FIFO 63, core 0), `earshot-out` (FIFO 62, core 0), `earshot-ai-big` (FIFO 20, cores 1–2), `earshot-ai-small` (FIFO 21, core 3), `earshot-supervisor` (FIFO 15, QPLMS), `earshot-ctl` (FIFO 12), `earshot-trace` (FIFO 10), and `earshot-chaos` (FIFO 10), plus `secpol` AI isolation.
  6. **Limits and credits**: Honest prototype caveats and full attribution/licence list (UW Aurchestra MIT, qnx-hvf Apache-2.0/GPL-2.0-or-later, Clarity MIT, ONNX Runtime MIT, LibriSpeech CC BY 4.0, CIPIC UC Regents notice, FSD50K/Freesound CC BY 3.0 & CC0 1.0).
- [`site/data.json`](/Users/vasu/Desktop/Earshot/site/data.json) — Manifest driving scenes, A/B/C track URLs, Three Laws cards, and the Numbers table using `"provenance": "qnx" | "mac-reference" | "placeholder"`.
- [`site/DATA_SCHEMA.md`](/Users/vasu/Desktop/Earshot/site/DATA_SCHEMA.md) — Schema reference and drop-in instructions so another agent can populate QNX outputs by editing `data.json` and `site/audio/` alone.
- [`site/audio/`](/Users/vasu/Desktop/Earshot/site/audio) — Converted 44.1 kHz stereo MP3 assets (`4.5 MB` total):
  - `demos/{01_office,02_street,03_applause}_{original,speech,earshot}.mp3` converted from `models/out/demo/*/` (`128 kbps`, `10 s` each). Verified post-encoding alignment in Python/FFmpeg: all three `01_office` MP3s decode to `(441000, 2)` samples with `speech + 0.1 * (original - speech)` matching `earshot` at `28.13 dB` SNR (MP3 coding floor).
  - `scenes/{cafe,talk_with_friend,street,kitchen,park,home_alone}_original.mp3` converted from `world/out/*/mix_binaural.wav` (`112 kbps`, `30 s` each).
  - `empathy/{clean,noisy,clean_with_loss,noisy_with_loss}.mp3` converted from `hearing/out/*.wav` (`128 kbps`, `10.4 s` each).

---

## Placeholder vs Real Data Status

Every entry in `site/data.json` is tagged with `"provenance"`:
- **`"qnx"`**: Standalone QNX guest ORT 1.24.4 compute timing and 60 s drift parity (`models/REPORT.md`), plus QNX stub-engine kill-recovery metrics (`qnx/logs/acceptance-stub-kills.log`).
- **`"mac-reference"`**: Real Mac Aurchestra streaming demos (`models/out/demo/01_office`, `02_street`, `03_applause`), 24-mixture subset evaluation (`models/REPORT.md`), 6 `world/` scene Original mixes, Clarity MSBG audible reference clips (`hearing/out/`), café HASPI smoke check (`hearing/out/eval_cafe_smoke.json`), and portable C core safety/limiter/NAL-R measurements (`core/REPORT.md`).
- **`"placeholder"` (`pending QNX run` badge in UI)**: Integrated QNX `earshot`/`speech`/`empathy` audio tracks for the 6 `world/` scenes, live QNX chaos audio clips for the Three Laws, and integrated QNX `make gate` / 6-scene HASPI metrics.

---

## Verification Results (Observed)

Served `site/` via `python3 -m http.server 8765 --bind 127.0.0.1` and verified in **Google Chrome 158.0.8127.109** (`--headless=new --autoplay-policy=no-user-gesture-required`) via Chrome DevTools Protocol after the final edit to `site/index.html`:

- **Console & network**: **0** console errors, **0** warnings, **0** failed requests or 4xx/5xx responses.
- **Responsive layout (no horizontal overflow)**:
  - Desktop `1440x900`: `scrollWidth = 1440`, `innerWidth = 1440` (`10` scene buttons, `3` law cards, `16` table rows).
  - Mobile `390x844`: `scrollWidth = 390`, `innerWidth = 390`.
- **Web Audio API playback & switching**:
  - Clicking Play on `01_office` transitioned `AudioContext.state` to `"running"`, fetched and decoded `01_office_speech.mp3`, `01_office_original.mp3`, and `01_office_earshot.mp3`, computed the client-side residual buffer (`residualKeys: ["01_office"]`), and advanced playback (`offset = 1.441 s`).
  - Switching `B (Earshot)` → `A (Original)` while playing kept `isPlaying: true` on the shared timeline (`offset: 1.441 s -> 1.793 s`).
  - Adjusting `Voices` (`+6 dB`) and `Everything else` (`-12 dB`) automatically switched to `earshot` remix mode and updated gains continuously (`offset: 2.044 s`).
  - Selecting `cafe` decoded `cafe_original.mp3` (`duration: 30 s`), displayed the `"Pending QNX run"` notice when `Earshot` was clicked, and disabled the live stem sliders as intended.
  - Selecting `msbg_empathy` decoded `noisy_with_loss.mp3`, `noisy.mp3`, and `clean.mp3`.
- **Screenshots** saved in [`site/screens/`](/Users/vasu/Desktop/Earshot/site/screens) and visually inspected:
  - Desktop (`1440x900`): `desktop_top.png`, `desktop_listen.png`, `desktop_mid.png`, `desktop_numbers.png`, `desktop_low.png`
  - Mobile (`390x844`): `mobile_top.png`, `mobile_listen.png`, `mobile_mid.png`, `mobile_low.png`

Note on audio verification: Headless Chrome verified `AudioContext` `"running"` state, MP3 decoding into `AudioBuffer`s, client-side residual buffer creation, shared-timeline offset continuity, and slider/gain state transitions; physical acoustic speaker output was not listened to by a human ear during this headless check.
