# Earshot live footage — editor handoff

> **Editing archive.** Capture times and frame exports are preserved. The local recording paths below describe the editing workspace. Raw production takes, telemetry and duplicate WAV files are omitted from the public source archive.

Use the ten MP4s in this directory. Everything was captured from the already-running secure QNX 8.0 guest: real ONNX workers, real DSP and real safety detector. No Mac audio playback was enabled. No guest reboot or Git commit was made.

| Script beat | Footage |
|---|---|
| 0:00 Empathy / 0:12 problem | Use `phone_mix.mp4` for product context. Its input/output WAVs are real processing comparisons; they **do not include an MSBG hearing-loss simulation**. |
| 0:24 Mix the world | `phone_mix.mp4`: Café → Street → Home, then both sliders sweep smoothly. Its `phone_mix/in.wav` and `out.wav` contain the full exact 30-second café run. |
| 0:40 Law 2 | `terminal_siren.mp4`: a swept siren is injected into kitchen input, then `safety:true` appears. `phone_laws_timing.mp4` shows the law cards and a real source siren safety banner. |
| 0:56 Law 1 | `terminal_kills.mp4`: three kills, each with SMALL fallback, restart and BIG recovery. `terminal_storm.mp4`: real 5-second CPU contention, RAW fallback and BIG recovery. `phone_chaos.mp4`: actual phone Kill AI action, live mix meters, then laws. |
| 1:14 Law 3 | `terminal_loud.mp4`: +40dB AI-candidate attack. Output WAV peak is −6.00000049dBFS. |
| 1:31 Why QNX | `terminal_system.mp4`: uname, priorities/last CPU, AI runmask, `/dev/earshot`, real stats. `terminal_security.mp4`: live `earshot_ai_t` and worker startup self-probe denials. |
| 1:53 Proof | `phone_laws_timing.mp4` and `terminal_system.mp4`; use measured values only. |
| 2:10 Limits | `phone_fit.mp4`: live moderate → mild → sloping → normal → moderate, with actual audiogram/NAL-R view. |

## Sync and events

Read `MANIFEST.md` for clip durations, UTC starts, audio offsets and key events. `manifest.json` is the machine-readable version with all telemetry transitions, control acknowledgements, hashes and exact audio file paths. Each clip has a same-name directory with the exact source-sequence-aligned `in.wav` and `out.wav`, `timing.csv`, `telemetry.jsonl`, live PID proof, bridge summary and analysis. WAVs are untouched: no normalization, trim, silence padding or resampling. For video t=0, start the WAV at `audio_at_video_start_s` in the manifest. A negative offset means footage starts just before the first audio packet. Terminal synchronization is estimated from the first typed-character echo, about 30ms uncertainty; WAV algorithmic delay and network RTT are separate.

The original asciinema recordings are retained unchanged. Terminal MP4s make one continuous cut at the live `clear` command and render that real recording using agg/ffmpeg at 1920×1080. No terminal text was changed. Phone MP4s use the T3 shared preview recorder's headless Chromium, 390×844 CSS pixels at DPR2; native output is 780×1688. Standalone Playwright `recordVideo` was not used because the active T3 browser tool policy requires the shared preview tools. The slider sweeps use real app input handlers and live guest commands; no mock telemetry is present. Phone delivery is transcoded to constant 30fps H.264 with the actual timing and picture preserved; the native recorder source and encoding hashes are documented in each clip directory. Some phone captures have a continuous tail trim to 24 seconds to stay inside the requested length and same-run audio.

## Claims to keep accurate

- Real kill supervision is Earshot's waitpid supervisor. The unchanged phone Chaos hint mentions QPLMS; that hint is inaccurate and must not support a QPLMS narration claim.
- This CPU storm stepped BIG → RAW → BIG. Do not label its intermediate rung SMALL.
- Each canonical audio capture has zero exact-zero output blocks and zero post-startup near-silent blocks. Some moderate-fit runs retain one near-silent initial block, as documented in the QNX reports.
- The isolated siren capture starts with safety false and later true. It does not establish the unmet 50ms target or a held-out false-alert rate.
- The security clip reads the existing, freshly restarted worker's self-probes live; it does not execute new attack code. Priority63/100 and sockets fail EPERM, output shm fails EACCES. AI identity is verified independently by pidin.
- Fit controls are live, but the empathy controls shown lower on that screen do not apply MSBG in this bridge.
- `frames/` contains inspected frame exports for every clip. `validation.json` records resolution, full decode, length, audio and privacy checks. `_attempt*` directories retain excluded takes for provenance.
