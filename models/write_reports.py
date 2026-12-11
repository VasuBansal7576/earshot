#!/usr/bin/env python3
"""Build provenance and report from actual saved measurements."""
from pathlib import Path
import hashlib,json,subprocess
ROOT=Path(__file__).resolve().parent

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def main():
 urls=json.loads((ROOT/'downloads/urls.json').read_text());rev='5197565959392e3a56376908cfb4a984c0f7c768';commit=subprocess.check_output(['git','-C',str(ROOT/'upstream'),'rev-parse','HEAD'],text=True).strip()
 manifest=[]
 for folder in ['downloads','out']:
  for p in sorted((ROOT/folder).rglob('*')):
   if p.is_file() and p.name not in ['SHA256SUMS.tsv','benchmark.html']:
    manifest.append({'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':sha(p),'url':urls.get(str(p.relative_to(ROOT)),'')})
 tracked=subprocess.check_output(['git','-C',str(ROOT/'upstream'),'ls-files'],text=True).splitlines()
 for name in tracked:
  p=ROOT/'upstream'/name
  if p.is_file():manifest.append({'path':'upstream/'+name,'bytes':p.stat().st_size,'sha256':sha(p),'url':f'https://github.com/ooshyun/fine_grained_soundscape_control/blob/{commit}/{name}'})
 tsv='path\tbytes\tsha256\turl\n'+''.join(f'{x["path"]}\t{x["bytes"]}\t{x["sha256"]}\t{x["url"]}\n' for x in manifest)
 (ROOT/'SHA256SUMS.tsv').write_text(tsv)
 files=[x for x in manifest if x['path'].endswith(('.pt','config.json')) or x['path']=='downloads/test-clean.tar.gz']
 table='| File | Bytes | SHA256 |\n|---|---:|---|\n'+''.join(f'| `{x["path"]}` | {x["bytes"]:,} | `{x["sha256"]}` |\n' for x in files)
 license_text=(ROOT/'downloads/LICENSE.TXT').read_text()
 source_bytes=sum(x['bytes'] for x in manifest if x['path'].startswith('downloads/'))
 prov=f'''# Provenance — Aurchestra feasibility probe

Measured/downloaded on 2026-12-11. All files created under `/Users/vasu/Desktop/Earshot/models/`; no project commit made.

## Verified identities

- Paper: [Fine-grained Soundscape Control for Augmented Hearing, arXiv 2603.00395v3](https://arxiv.org/abs/2603.00395v3). Authors Seunghyun Oh, Malek Itani, Aseem Gauri, Shyamnath Gollakota; arXiv identifies MobiSys 2026 and [ACM DOI 10.1145/3745756.3809210](https://doi.org/10.1145/3745756.3809210). Local HTML: `downloads/paper.html`.
- Code: https://github.com/ooshyun/fine_grained_soundscape_control.git ; exact tested commit `{commit}`. Shallow clone, no submodules required for TFGridNet. Local `upstream/` remains unmodified (generated Python caches only).
- Weights: https://huggingface.co/ooshyun/fine_grained_soundscape_control ; exact revision `{rev}`. Downloaded actual binary checkpoints, not LFS pointer files. Strict state dict loading succeeds for all four variants.
- Hugging Face model card declares `license: mit`; **there is no MIT licence text file in the model repository or tested code tree**. GitHub metadata returns `license: null`; `/license` returns HTTP 404 (`downloads/github-license.json`). The pinned README explicitly declares the code MIT-licensed (lines 98 and 379–381), and paper Appendix D independently states “Code licenses: MIT”. The first probe missed those declarations; the code MIT declaration is now verified. A standalone MIT licence/copyright text file remains absent; none has been invented or borrowed.
- Checkpoint filenames: `best.pt` is the main measured artifact for each variant; `last.pt` downloaded for small/big quality controls because upstream `load_pretrained` prefers last. Their measurements are labelled separately.

## Exact asset URLs and hashes

`downloads/urls.json` maps every remotely fetched asset to its exact URL, including immutable HF revision paths. `SHA256SUMS.tsv` records byte sizes and SHA256 for every downloaded file, extracted audio asset, generated ONNX/WAV/measurement, and tracked upstream source file. The key binary/config hashes are:

{table}

There are {source_bytes:,} bytes of retained downloaded/extracted assets (some extracted files duplicate archive content). The official speech archive is ~346 MB, checkpoint assets are ~59 MB, and uv logged ~200–250 MB of compressed wheels; source clone is a few MB. No 125 GB dataset or SED model was fetched. Total download remained well below 5 GB; whole working tree including extracted packages/cache was about 2.2 GB. `logs/install.log` records packages downloaded. `requirements.lock.txt` pins installed versions.

## Licence file text — exact, not substituted

Code: **README declares MIT**, corroborated by paper Appendix D. No standalone LICENSE/COPYING file found at the tested commit; GitHub `/license`: HTTP 404. The API result is a missing-file observation, not proof that the README lacks a licence declaration.
Weights: **no LICENSE file present**; card YAML declaration only: `license: mit`.

Official LibriSpeech archive's `LibriSpeech/LICENSE.TXT`, copied verbatim below and saved as `downloads/LICENSE.TXT`:

```text
{license_text.rstrip()}
```

Speech attribution: LibriSpeech (Vassil Panayotov, 2014), derived from LibriVox; [OpenSLR SLR12](https://www.openslr.org/12/), CC BY 4.0. Exact archive URL `https://www.openslr.org/resources/12/test-clean.tar.gz`. Used members are in `out/audio.json`; only their audio is concatenated/cropped to 12 seconds. Archive `README.TXT`, `SPEAKERS.TXT`, `CHAPTERS.TXT` are preserved locally. Spatialization and additive noise/siren are newly generated by `make_audio.py`; generated noise/siren are dedicated CC0. Combined speech-containing clips retain CC BY 4.0 attribution.

This is synthetic binaural audio: actual recorded speech plus generated interference with independent interaural delay/level cues, not a recording from ear microphones and not a CIPIC convolution. The learned checkpoint outputs mono tracks, as in its training code.
'''
 (ROOT/'PROVENANCE.md').write_text(prov)
 bench=json.loads((ROOT/'out/bench.json').read_text());parity=json.loads((ROOT/'out/parity.json').read_text());quality=json.loads((ROOT/'out/audio-results.json').read_text());controls=json.loads((ROOT/'out/quality-controls.json').read_text());scaled=json.loads((ROOT/'out/scaled-audio.json').read_text())
 bt='| Model | Threads | p50 ms | p99 ms | Max ms | >3 ms / >6 ms |\n|---|---:|---:|---:|---:|---:|\n'+''.join(f'| {r["model"]} | {r["threads"]} | {r["p50_ms"]:.3f} | {r["p99_ms"]:.3f} | {r["max_ms"]:.3f} | {r["over_3ms"]} / {r["over_6ms"]} |\n' for r in bench)
 pt='| Model | Max audio error | Output SNR dB | Stream vs original one-shot max error |\n|---|---:|---:|---:|\n'+''.join(f'| {r["model"]} | {r["max_abs_onnx_vs_original_torch"]:.3g} | {r["snr_db_onnx_vs_original_torch"]:.2f} | {r["max_abs_stream_vs_offline_torch"]:.3g} |\n' for r in parity)
 qt='| Model (best.pt) | Input SNR dB | Speech output SNR dB | SNR improvement dB |\n|---|---:|---:|---:|\n'+''.join(f'| {r["model"]} | {r["input_snr_db"]:.2f} | {r["output_snr_db"]:.2f} | {r["snri_db"]:+.2f} |\n' for r in quality)
 ct='| Model | Weights | Input gain (inverse applied to output) | Output SNR dB | Improvement dB |\n|---|---|---:|---:|---:|\n'+''.join(f'| {r["model"]} | {r["checkpoint"]} | {r["input_gain"]:g} | {r["output_snr_db"]:.2f} | {r["snri_db"]:+.2f} |\n' for r in controls)
 report=f'''# Aurchestra on Apple M4 — measured feasibility

## Decision

**GO for a Mac prototype using the large single-output checkpoint; NO-GO for declaring the complete Earshot AI validated.** All four downloaded checkpoints run, export and pass audio parity. Every host p99 fits the 3 ms target, but 5-output/2-thread and both 20-output runs exceed the 6 ms budget at least once. The 20-output speech track fails this scene, and small does not improve its speech SNR. Large single-output at fixed 0.01 input gain gives {scaled['snri_db']:.2f} dB improvement over the full 12-second test. This does not establish QNX timing, quality across scenes, binaural output preservation, safe hearing-aid behavior, or suitability of the datasets for unrestricted reuse.

## Host and exact scope

Apple M4 MacBook Air, 16 GiB RAM; macOS 26.2 build 25C56; arm64; uv-managed CPython 3.11.14 at `models/.venv`; PyTorch 2.15.0, ONNX 1.23.2, ONNX Runtime 1.32.0 CPUExecutionProvider. Installed package pins: `requirements.lock.txt`. All work stayed in `models/`; README and plan sections A/latency were read, no outside source edits and no commit.

The [paper](https://arxiv.org/abs/2603.00395v3), [code](https://github.com/ooshyun/fine_grained_soundscape_control), and [public weights](https://huggingface.co/ooshyun/fine_grained_soundscape_control) are real. Exact revisions/URLs/byte counts/hashes/licence evidence: `PROVENANCE.md`, `downloads/urls.json`, `SHA256SUMS.tsv`. HF declares MIT; no licence file text exists in the code/model repositories at these revisions, and GitHub reports no licence. The code MIT declaration is verified in the README and paper Appendix D; the earlier inference from a missing standalone file was too strong.

## What was actually downloaded

| Local name | HF alias | Actual trainable parameters | Layers | Inputs → outputs |
|---|---|---:|---:|---|
| small | raspberry_pi | 416,690 | 6 | 2 ears → 1 mono selected class |
| big | orange_pi | 498,146 | 6 | 2 ears → 1 mono selected class |
| big5 | orange_pi_5out | 500,458 | 6 | 2 ears → 5 mono selected classes |
| big20 | orange_pi_20out | 509,128 | 6 | 2 ears → 20 mono class channels |

These measured counts differ from the card's claimed 0.5M/3-layer small and 1.9M large; checkpoint/config identities take precedence. All learned tensor names/shapes load with `strict=True`, no missing/unexpected keys. Main export/parity/bench uses `best.pt`, not a claim of having reproduced the paper's final reported models/quality. Small and big `last.pt` are also downloaded and tested in the separate quality controls.

## Streaming contract

16,000 Hz, 96 new samples/block (6 ms), 64-sample lookahead (4 ms), 96-sample lookback; rectangular 256-point STFT with 129 complex bins. One exported step takes `audio [1,2,96]`, dynamic `embedding [1,20]`, and explicit float32 state. It emits `output [1,nO,96]` and every updated state tensor. Each `out/*-interface.json` lists names, shapes and order. Batch size is fixed at 1.

State includes rolling audio `[1,2,160]`, causal input conv `[1,4,2,129]`, deconv `[1,D,2,129]`, six LSTM hidden/cell pairs `[1,129,64]`, and synthesis `[nO,160,2]`. Frequency recurrence is bidirectional within the current frame; temporal recurrence is causal. Zero initialization carries a 64-sample startup shift relative to source timestamps. Keep that delay in a live pipeline; listening WAVs trim it and include one zero flush block. Algorithmic buffering is approximately 10 ms before compute/I/O, not 6 ms end-to-end.

Class indices (alphabetical, matching dataset and SED source):

`alarm_clock, baby_cry, birds_chirping, car_horn, cat, cock_a_doodle_doo, computer_typing, cricket, dog, door_knock, glass_breaking, gunshot, hammer, music, ocean, singing, siren, speech, thunderstorm, toilet_flush`.

Speech is index 17. Single-output checkpoints use one-hot conditioning and need another model execution/state per additional class. Five-output channels follow the sorted selected-class order; our five selected labels are alarm_clock, birds_chirping, dog, siren, speech, so speech channel is 4. Twenty-output channels use global class indices. These are learned supported classes, not proof that the model detects or separates all of them accurately. Outputs target the **mean of both ears**, as upstream training code confirms; dual-mono playback is not preservation of spatial hearing.

## Export and numerical checks

Direct legacy PyTorch ONNX export failed for all variants: `RuntimeError: Unknown number type: complex`. `export_onnx.py` replaces FFT/IFFT with equivalent fixed float32 DFT matrices and replaces overlap-add with a fixed one-block expression; neural weights are untouched. Opset 18, standard ONNX ops, no external weights file or custom kernel. ONNX checker succeeds for every model.

An upstream bug retains up to 160 synthesis frames because it slices the frame axis using a sample-window length. The adapter retains 2 sufficient frames. The initial state-size failure is recorded, and final streaming output is additionally checked against the **unmodified one-shot upstream network**, not merely against the export wrapper.

500 consecutive real-audio blocks (3 seconds) per model, independent carried states for original FFT PyTorch, real-matrix PyTorch and ONNX. Zero states only at start. All output comparisons pass max error ≤1e-4 and output SNR ≥60 dB:

{pt}

`out/parity.json` has complete results, including matrix-vs-FFT and all-state errors. The maximum internal-state error for small is ~2.10e-4; audio error remains ~3.13e-7. The acceptance threshold above applies to audio, not to every recurrent cell. Parity WAVs: `out/{{model}}_parity_pytorch.wav`, `out/{{model}}_parity_onnx.wav`.

## CPU compute timing — actual 10,000-block runs

Each row is one sequential 10,000-block run after 300 warmup blocks. One ORT session at a time. 1/2 intra-op threads, 1 inter-op thread, sequential executor, CPU provider. `perf_counter_ns` surrounds `session.run` plus feeding every returned state into the next call; includes DFT/IDFT, tensor outputs and Python state round trip. Input blocks repeat the 12-second real waveform. Model/session creation, warmup, WAV I/O, scheduling/audio-device delay, QNX IPC and safety/mixing processing are excluded.

{bt}

Raw nanoseconds: `out/bench-{{model}}-{{threads}}t-ns.npy`. Machine-readable metadata: `out/bench.json`; stdout `logs/bench.log`. Workload/clock/thermal state, OS scheduling and other agents' host activity were not controlled. No affinity, QNX VM, real-time deadline or concurrent big+small ladder test was run. These are host feasibility measurements, not a 6 ms worst-case guarantee or QNX timing. The 10 ms buffering remains in addition to compute.

## Real WAVs and quality limitations

Input: actual CC BY 4.0 LibriSpeech speech, deterministic generated pink-ish noise and synthetic siren. Two ears have independent delay/level cues; no HRTF or recorded binaural microphones. Exactly 12 seconds, stereo, 16 kHz, float32 WAV; hashes and exact corpus members recorded. Training targets use mean-of-ears references, so the final diagnostic uses the same target convention. No hearing-loss simulation, HASPI or listening-panel test ran.

Listen to:

- `out/input_mix.wav`
- `out/big_gain0.01_speech_kept_onnx.wav` — recommended positive-result listening clip, matched PyTorch file beside it
- `out/small_speech_kept.wav`
- `out/big_speech_kept.wav`
- `out/big5_speech_kept.wav`
- `out/big20_speech_kept.wav`
- `out/{{model}}_separated_pytorch.wav` for all emitted class channels; `*_dual_mono.wav` for stereo playback convenience.
- `out/reference_speech_binaural.wav`, `reference_noise_binaural.wav`, `reference_siren_binaural.wav` for known stems.

The unscaled clip's speech scores (no fitted gain, no score-maximizing time shift):

{qt}

This custom scene is not an in-distribution reproduction of the paper dataset: near-full-scale input, simple ITD/ILD spatialization, synthetic siren/noise. The following **3-second diagnostic** tests a fixed 0.01 input gain (inverse output gain) and upstream-preferred `last.pt`; it also requests speech alone for multi-output checkpoints. Scores must be compared within that 3-second diagnostic, not against the 12-second table:

{ct}

`out/quality-controls.json` records every row and output filename. The 20-output speech track can be extremely weak on this scene; it is unsuitable for claiming reliable all-class metering on this evidence. Do not present successful numerical parity as useful sound separation. No subjective listening result is claimed.

Full **12-second** confirmation of the promising large-model input-level control: fixed 0.01 input gain, 100× output gain, same best.pt and same original mixture. Input SNR {scaled['input_snr_db']:.2f} dB → output SNR {scaled['output_snr_db']:.2f} dB, improvement **+{scaled['snri_db']:.2f} dB**. Full-stream original PyTorch/ONNX parity max error {scaled['max_abs_ort_vs_original_torch']:.3g}, SNR {scaled['parity_snr_db']:.2f} dB, output peak {scaled['peak']:.3f}, all finite. Exact results: `out/scaled-audio.json`. Listen to `out/big_gain0.01_speech_kept_onnx.wav` and `out/big_gain0.01_speech_kept_pytorch.wav`. This confirms a usable result on one scene; it does not determine a robust automatic level policy or reproduce the paper's reported 12 dB gains.

## Failures, workarounds and reproduction

Every observed failure/workaround is described in `failures.md`, including the failed speech URL, missing standalone licence file, direct export errors, synthesis-state issue and corrected exploratory quality reference. Full tracebacks and logs are retained. The main tests actually ran; commands below recreate the final artifacts:

```sh
cd /Users/vasu/Desktop/Earshot/models
# Existing source was cloned here and not modified:
git clone --depth 1 https://github.com/ooshyun/fine_grained_soundscape_control.git upstream
git -C upstream fetch --depth 1 origin {commit}
git -C upstream checkout --detach {commit}
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv venv --python 3.11 .venv
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv pip install --python .venv/bin/python -r requirements.lock.txt
.venv/bin/python fetch.py
.venv/bin/python make_audio.py --prepare-only
.venv/bin/python export_onnx.py --try-direct > logs/export.log 2>&1
.venv/bin/python parity.py > logs/parity.log 2>&1
.venv/bin/python make_audio.py --render-only > logs/audio-render.log 2>&1
# Run benchmarks alone, not concurrently with inference/rendering checks.
.venv/bin/python bench.py > logs/bench.log 2>&1
.venv/bin/python quality_controls.py > logs/quality-controls.log 2>&1
.venv/bin/python render_scaled.py > logs/scaled-render.log 2>&1
.venv/bin/python write_reports.py
```

For an existing populated directory, skip `git clone` and environment creation. Initial install used the minimal inference/export packages listed in `logs/install.log`, rather than the upstream training/SED dependency stack. `torchaudio` is installed but unused by these scripts.

Next decision gates: confirm intended checkpoint identities and applicable dataset reuse terms; select an input-level policy based on representative scenes; verify class quality and stability with actual HRTFs; port **the exact hashed ONNX files** to QNX ORT and rerun parity/timing there. Public claims about safe hearing-aid behavior, guaranteed worst-case deadlines or preserved binaural localization remain no-go on this probe.
'''
 (ROOT/'REPORT.md').write_text(report)
 # Standalone, dependency-free bar chart for the measured comparison.
 rows=''.join(f'<div class="row"><span>{r["model"]} · {r["threads"]}t</span><div class="track"><div class="bar" style="width:{r["p99_ms"]/6*100:.2f}%"></div><i style="left:50%"></i></div><b>{r["p99_ms"]:.2f}</b></div>' for r in bench)
 chart='''<!doctype html><html><head><meta charset="utf-8"><style>:root{color:var(--foreground);font-family:var(--font-sans)}body{margin:0}.row{display:grid;grid-template-columns:110px 1fr 42px;gap:10px;align-items:center;margin:12px 0;font-size:13px}.track{position:relative;height:18px;background:var(--secondary);border-radius:3px}.bar{height:18px;background:var(--chart-1);border-radius:3px}i{position:absolute;top:-4px;height:26px;border-left:1px dashed var(--warning)}b{font-family:var(--font-mono);font-weight:500}p{font-size:13px;color:var(--muted-foreground)}h3{font-size:16px;margin:12px 0}.legend{display:flex;justify-content:space-between;font-size:12px;color:var(--muted-foreground)}</style></head><body><h3>Measured host p99 compute · milliseconds</h3><p>10,000 blocks per run · Apple M4 · CPU ONNX Runtime</p>'''+rows+'''<div class="legend"><span>0 ms</span><span>3 ms target (dashed)</span><span>6 ms budget</span></div><p>macOS measurements. QNX timing, end-to-end delay and separation quality remain separate gates.</p></body></html>'''
 (ROOT/'out/benchmark.html').write_text(chart)
 print('Wrote REPORT.md, PROVENANCE.md, SHA256SUMS.tsv and out/benchmark.html')
if __name__=='__main__':main()
