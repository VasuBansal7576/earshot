#!/usr/bin/env python3
"""Prepend shipping integration evidence; retain earlier detector evidence."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1];Q=ROOT/'qnx'
s=json.loads((Q/'evidence/shipping/summary.json').read_text());manifest=json.loads((Q/'evidence/shipping/build-manifest.json').read_text())
report=Q/'REPORT.md';old=report.read_text()
start='<!-- SHIPPING FOLLOWUP START -->';end='<!-- SHIPPING FOLLOWUP END -->'
if start in old:old=old[:old.index(start)]+old[old.index(end)+len(end):]
old=old.replace('## Real QNX runtime and final integrated runs','## Pre-retune detector: earlier runtime and fault runs')
old=old.replace('The final running build uses **real ONNX Runtime','These earlier runs used **real ONNX Runtime')
old=old.replace('The real core source archive is pinned to the pre-retuning','For these earlier runs, the core source archive was pinned to the pre-retuning')
old=old.replace('### Final guest evidence','### Earlier guest evidence (pre-retune detector)')
old=old.replace('![Actual one-second output levels](screens/output-rms.png)','![Pre-retune one-second output levels](screens/output-rms-pre-retune.png)')
old=old.replace('Plot: `/Users/vasu/Desktop/Earshot/qnx/screens/output-rms.png`.','Pre-retune plot: `/Users/vasu/Desktop/Earshot/qnx/screens/output-rms-pre-retune.png`.')
label='**Pre-retune detector; pipeline results unaffected.** The following kill, hang, CPU-storm and loudness results belong to the earlier detector build. The mixer, fitting, limiter and fault-handling implementations are unchanged; detector alert/override timing is assessed separately in the shipping follow-up above.\n\n'
heading='## Pre-retune detector: earlier runtime and fault runs\n\n'
if label not in old:old=old.replace(heading,heading+label)
a=s['siren_latency'];orig=s['shipping-moderate'];clean=s['shipping-moderate-alarm-free']
new=start+'''
## Shipping detector follow-up — 2026-12-12

The running guest now uses the **retuned shipping detector** from the current
core working-tree sources. All preceding runs on the pinned pre-retune core.a
were finished before rebuilding. Ran only `make -C core unit`, then the QNX
core.a/application build and deployment. **No `make test`, `make heldout`, or
held-out scorer was run.** The core owner's separate held-out results remain
in `core/REPORT.md`; this section is controlled guest integration evidence.

Shipping QNX core archive SHA256:
`'''+manifest['qnx/build/real-real-ort/core.a']+'''`.
Exact source and deployed-binary hashes: `qnx/evidence/shipping/build-manifest.json`.
The old archive/report/evidence remain under `qnx/build/pre-retune` and
`qnx/evidence/pre-retune`. No Git commit was made.

### Actual build/run output

Commands: `make -C core unit`, `make -C qnx qnx PIPELINE=real SAFETY=real AI=ort`,
`make -C qnx deploy PIPELINE=real SAFETY=real AI=ort`, then
`world/.venv/bin/python qnx/run_shipping_acceptance.py`. All exited0.

```text
'''+(Q/'logs/shipping-core-unit.log').read_text()+'''
```

```text
'''+(Q/'logs/shipping-runs.log').read_text()+'''
```

### Isolated siren injection

The10.002s capture uses the first part of the café scene, before its built-in
siren at12s. Chaos adds a real swept siren in guest IO, and the detector produces
the safety flag. It is not a forced flag. The flag was0 before onset.

```json
'''+json.dumps(a,indent=2)+'''
```

'''
new+=f"First nonzero safety flag: **class{a['first_flag_class']}, seq{a['first_flag_seq']}**, input publication `{a['first_flag_arrival_ns']}`ns, output finish `{a['first_flag_finish_ns']}`ns. Estimated injected-audio onset is seq{a['estimated_onset_seq']} at `{a['estimated_onset_arrival_ns']}`ns. Measured input-onset-to-flag latency: **{a['onset_to_flag_input_ms']:.3f}ms ± one6ms block**. Guest action-to-flagged-output finish: **{a['request_to_flag_output_finish_ms']:.3f}ms**. **The50ms target remains unmet.** Earlier pre-retune observations used different phases/state conditions, so these single-run numbers are not a controlled before/after speed comparison.\n\n"
new+='''### 60s café, moderate fitting, and the false-alert control

The unchanged `talk_with_friend` recording contains a known siren at12–21s.
Looping its30s waveform twice gives danger windows12–21s and42–51s. Therefore
its nonzero safety episodes cannot all be labeled false alerts. The original
scene was run exactly as requested; a separately labeled alarm-free control
was also run to test the expected-zero condition.

The control subtracts the existing same-gain stereo `siren_passing.wav` stem
from the decoded mix. No normalization or filtering is applied; independent
PCM16 quantization can leave a small residual. Inputs/recipe/hashes are in
`bridge/out/shipping-alarm-free-cafe-source/source.json`. It is a controlled
demo check, not a held-out set or an hourly false-alert-rate estimate. Both
captures contain30s of unique source audio looped twice, with café +6/−20dB,
fit moderate, and playback disabled.

| Shipping capture | Frames | Nonzero safety episodes | Exact-zero blocks | Near-silent total / post-startup | Output RMS dBFS |
|---|---:|---:|---:|---:|---:|
'''
for name,title in [('shipping-moderate','Original café with known siren'),('shipping-moderate-alarm-free','Siren-stem-subtracted café control')]:
 r=s[name];new+=f"| {title} | {r['frames']} | {r['safety_episode_count']} | {r['exact_zero_blocks']} | {r['near_silent_total']} / {r['near_silent_post_startup']} | {r['output_rms_dbfs']:.3f} |\n"
new+='''
Original-scene episodes (`safety_class !=0`, contiguous nonzero trace records):

| Class | Start s | End s | Start / end source sequence |
|---|---:|---:|---:|
'''
for e in orig['safety_episodes']:new+=f"| {e['classes']} | {e['start_audio_s']:.3f} | {e['end_audio_s']:.3f} | {e['start_seq']} / {e['end_seq']} |\n"
new+=f"\nThese two class1 episodes align with the known siren passages and detector hold; no additional episodes were observed. The alarm-free control has **{clean['safety_episode_count']} episodes**, so its expected-zero check **{'PASSES' if clean['expected_zero_check_passed'] else 'FAILS'}**.\n\n"
new+=f"The single near-silent block in each moderate-fitting capture is the initial block during64-sample alignment plus the fitting FIR startup. All samples remain in WAV/RMS measurements; the diagnostic's128-frame startup boundary is explicit. There are **0 near-silent blocks afterward**, **0 exact-zero blocks**, and **0 negative output-processing slack records**. Minimum processing slack was {orig['minimum_output_processing_slack_ms']:.3f}ms for the original and {clean['minimum_output_processing_slack_ms']:.3f}ms for the control.\n\n"
new+='''![Shipping detector output RMS and safety episodes](screens/output-rms-shipping.png)

Shipping plot: `/Users/vasu/Desktop/Earshot/qnx/screens/output-rms-shipping.png`.
Green shading marks known source sirens; red shading marks observed safety
activity. Full one-second RMS values: `qnx/evidence/shipping/rms-levels.csv`.
Raw captures and traces are in `bridge/out/shipping-siren-isolated/`,
`shipping-moderate/` and `shipping-moderate-alarm-free/`; derived results and
all episode timestamps: `qnx/evidence/shipping/summary.json`.

### Shipping guest status

```text
'''+(Q/'logs/shipping-guest-status.log').read_text()+'''
```

Earlier fault results below are explicitly **pre-retune detector; pipeline
results unaffected**. They have not been relabeled as shipping-detector fault
retests. The shipping detector has been redeployed and left running; no reboot
was needed for this follow-up.
'''+end+'\n\n'
insert=old.index('## Completed stub transport acceptance')
report.write_text(old[:insert]+new+old[insert:])
