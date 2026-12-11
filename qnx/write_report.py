#!/usr/bin/env python3
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1];Q=ROOT/'qnx';s=json.loads((Q/'evidence/acceptance-summary.json').read_text())
p=Q/'REPORT.md';old=p.read_text()
if '<!-- SHIPPING FOLLOWUP START -->' in old:raise SystemExit('Shipping report present; use write_shipping_report.py to preserve current detector evidence')
base=old[:old.index('## Real engine and secure profile')].replace('Work in progress, 2026-12-11.','Runtime implementation and bounded validation, 2026-12-11/12.')
r='''## Real QNX runtime and final integrated runs

The final running build uses **real ONNX Runtime big/last and small/last**, the
real portable C11 core mixer/ladder/NAL-R fitting/limiter, and the real non-AI
safety engine. Big runs FIFO20 on cores1–2 (including its ORT helper); small
FIFO21 on core3. Output FIFO62, safety FIFO63 and IO FIFO61 use core0. The
engine gets AGC-normalized stereo, returns mono64 samples late, and the wrapper
restores the source sample's gain through its64-sample gain FIFO. New source
sequences reset neural/AGC and detector stream state. Output flushes bounded
sample history into scratch; no profile redesign, heap or AI wait occurs in
its output handler. The real core source archive is pinned to the pre-retuning
build associated with **a11bda2**; archive SHA256:
`b8191d8e7c2dff2edf6be9ce537ea6026c47f7783f91f8ec19d049aa7e7bf659`.
No held-out scoring or `core test`/`heldout` target was run by this task.

Guest model/library installation is under `/data/earshot/models` and
`/data/earshot/lib`, not dependent on `/tmp`. The default real preset is café
(+6dB speech, −20dB rest), fit normal. `/dev/earshot` is a real QNX resource
manager. A single controller thread combines QNX dispatch/select readiness,
HTTP, WebSocket framing and periodic10Hz stats. All six files work. Phone
commands/range rejection and the RFC6455 handshake were exercised against the
real guest. Empathy commands currently store state; no MSBG audio is applied
by this bridge. See `BUILD.md` and `PROTOCOL.md` for commands and timing definitions.

Every row below is an actual silent (`--no-play`) run. Per-run exact captures,
JSON summary, timing CSV and trace are in `bridge/out/<run>/`.

| Run | Captured frames | Exact-zero output blocks | Post-startup near-silent blocks | Output RMS dBFS | Minimum output-processing slack ms |
|---|---:|---:|---:|---:|---:|
'''
for n in ['real-normal','real-moderate','real-kills','real-storm','real-loud','real-siren']:
 a=s[n];r+=f"| {n} | {a['frames']} | {a['silent_blocks']} | {a['post_startup_near_silent_blocks']} | {a['overall_rms_dbfs']:.3f} | {a['min_output_processing_slack_ms']:.3f} |\n"
r+='''
Normal and moderate runs are60s each, café +6/−20; normal fitting is used for
fault rows. The kill run is60s and contains20 actual SIGKILLs. Storm, loud and
siren runs are15s each. Every requested frame returned, finite, in sequence.
All final six runs have **zero negative output-processing slack records**.
Slack is output's own6ms processing budget, not a kernel/DAC deadline metric.
The moderate capture has one initial6ms block at approximately −100.52dBFS
because of64-sample alignment plus the fitting FIR's64-sample group delay.
It is not exact-zero; the diagnostic explicitly retains that initial block and
uses a documented128-frame startup boundary for the post-startup count. No
samples/warmup were removed from any WAV or RMS plot.

### RMS over time

![Actual one-second output levels](screens/output-rms.png)

Plot: `/Users/vasu/Desktop/Earshot/qnx/screens/output-rms.png`.
All one-second values: `qnx/evidence/rms-levels.csv`. Levels follow the scene
and repeat on its second30s pass; there is no cumulative fade toward silence.
These are waveform RMS measurements, not subjective intelligibility scores.

### Actual fault outcomes

'''
k=s['real-kills'];rt=k['restart_ms'];r+=f"20/20 BIG replacements initialized, **0 silent blocks**. Host request-to-ready observation: median **{rt['median']:.3f}ms**, range **{rt['min']:.3f}–{rt['max']:.3f}ms**. This includes SSH/polling and is not neural warmup or exact kernel restart latency. Rendered source counts: `{k['rendered_ladder']}` (0 RAW,1 SMALL,2 BIG). Per-kill records: `bridge/out/real-kills/kills.json`.\n\n"
a=s['real-storm'];r+=f"The normal phone CPU storm launches three real FIFO21 hogs for5s, pinned to AI cores1,2,3, leaving core0 for I/O. Both AIs remain alive, the ladder falls back to RAW, then returns to BIG: `{a['rendered_ladder']}`. The15s capture completed in **{a['elapsed_s']:.3f}s**, with {a['host_held_blocks']} end/drain held block and0 silent blocks. Real SIGSTOP/SIGCONT for2s was also exercised in `bridge/out/real-hang/`, with0 silent blocks. Every action/result and hog PID/mask/timestamp is in guest chaos logs.\n\n"
a=s['real-loud'];r+=f"A real +40dB candidate spike (`×100`) was injected into both AI workers. Actual `out.wav` peak **{a['peak']:.10f}**, or **{a['peak_dbfs']:.8f}dBFS**, against the **−6.00000000dBFS** ceiling. Maximum recorded limiter reduction: **{a['max_limiter_gr_db']:.4f}dB**. Output recovers afterward, as the RMS plot shows.\n\n"
a=s['siren_latency'];r+=f'''The injected siren is actual swept audio added in IO before the raw/AI/safety
lanes; the flag is produced by the detector, not directly set by chaos.
The final clean run's first nonzero safety trace is **class{a['first_safety_class']}, seq{a['first_safety_seq']}**.

```json
'''+json.dumps(a,indent=2)+'''
```

'''
r+=f"Measured onset-to-first-flag input latency is **{a['input_block_latency_ms']:.3f}ms**, with one6ms block uncertainty in onset. Request-to-first-flagged output finish is **{a['request_to_first_safety_finish_ms']:.3f}ms**. A separate earlier isolated10s run measured287.869ms with the same pinned detector and a different oscillator phase. **Neither meets the50ms target.** This is an open detector acceptance failure; ongoing threshold tuning was intentionally not incorporated or scored here.\n\n"
r+='''### Confinement and supervision

The secure development image booted with all standard services and working SSH;
QEMU remains running, PID recorded in `infra/state/qemu.pid` (62726). It has
procnto `-P31` (unprivileged maximum30), the0x6 startup cluster, `secpolcompile`
and `slm`. `boot_qnx.sh --secure` was rerun and adopted the existing process;
`start.sh` was rerun and reported already running. No second QEMU was launched.

Both AI workers enter **earshot_ai_t**, verified by pidin, after opening only
read-only input/control and their private writable result mappings. Actual
startup probes on each worker:

```text
secpol transition rc=0 errno=0 (No error) target_type=2 enforced
denial output shm O_RDWR fd=-1 errno=13 (Permission denied)
denial raise20to63 rc=-1 errno=1 (Operation not permitted)
denial raise20to100 rc=-1 errno=1 (Operation not permitted)
socket probe fd=-1 errno=1
denial regain uid0 rc=-1 errno=1 (Operation not permitted)
denial control mprotect RW rc=-1 errno=13 (Permission denied)
```

Output denial is root-owned0600 DAC plus absence of any writable output mapping.
Socket denial is the security policy channel boundary; priority63/100 denial
uses the lowered ceiling and denied priority ability. AI can still change
priority within the unprivileged range up to30. The base/SSH roles remain
intentionally permissive development roles; this is AI confinement, not a
production whole-system security claim. See `SECURE_STATUS.md` for exact policy,
boot failures, recovery and one-way type-transition setup.

No QPLMS binary/docs were found. SDK SLM was found and included in the profile,
but **the tested restart mechanism is the small waitpid supervisor**, one per
AI worker. No QPLMS or SLM supervision result is claimed.

### Final guest evidence

Actual commands: `uname -a`, `ls /dev/earshot`, `cat /dev/earshot/stats`,
`pidin -p <each process>`, runmasks/types and repeated start:

```text
'''+(Q/'logs/guest-real-final-status.log').read_text()+'''
```

The Mac browser was observed **BIG / LIVE** on the real controller, showing
actual changing meters and an explicit real-runtime/research-prototype banner.
390×844 screenshot: `qnx/screens/real-live.png` (Retina original retained as
`real-live-2x.png`). No phone mock server or precomputed guest output was used.

### Failures retained and limits

- The first real pipeline faded to nearly inaudible values (about−141dBFS),
  despite not being exact-zero. Its captures remain in `bridge/out/real-smoke/`
  and `real-raw-diagnostic/`. Core's gain/limiter feedback was fixed by its owner;
  final runs include an independent near-silence diagnostic and RMS curves.
- The first two-worker supervisor tried writing its read-only AI metadata map
  after child exit. That write was removed. The failed capture/log remain in
  `real-ai-stub-pipeline-kills-failed-supervisor`; successful20-kill runs followed.
- An early stream reset rebuilt cached FIR profiles inside output and caused
  approximately44ms negative first-block slack. It was replaced by bounded
  scratch-only sample-history flushing; final two60s runs and fault reruns have
  no negative processing slack. Historical traces remain in `trace-real-full.jsonl`.
- Four all-core FIFO21 hogs could starve guest networking, even though the guest
  output handler kept emitting held raw blocks. A real-AI/stub-pipeline15s audio
  capture took18.38s and recorded554 held blocks. That complete capture remains
  in `real-ai-stub-pipeline-storm/`; historical real-core trace/derived metrics
  are also retained. Normal phone storm is now scoped to AI cores1–3. No
  all-core/no-transport-dropout or million-block gate is claimed.
- The first siren-latency attempt inherited detector state from the preceding
  stream, which ended during the scene's built-in12–21s siren. That latency is
  invalid; preserved in `real-siren-stale-detector-state/`. The wrapper now resets
  detector stream state at host sequence boundaries. Clean runs remain too slow
  for50ms, as quantified above.
- ORT emitted unknown-CPU and duplicate-schema initialization warnings. They are
  retained in the guest supervisor logs. Initialization and real neural steps
  succeeded; this does not independently reproduce model-quality/held-out claims.
- Automated tests played **no** speaker/earbud sound. CoreAudio/microphone code is
  present, but Bluetooth device selection, microphone permissions, subjective
  listening and acoustic latency need the user's on-camera run. There is no
  MSBG path, clinical validation, complete held-out siren validation, kernel
  tracelogger/Perfetto capture, boot-autostart measurement or million-block test.

Source/build identities: `qnx/evidence/build-manifest.json`; derived results:
`qnx/evidence/acceptance-summary.json`. Generated binaries/models are ignored,
not committed. This task made **no Git commits** and edited only `qnx/`,
`bridge/`, and the explicitly requested `infra/boot_qnx.sh`.
'''
p.write_text(base+r)
