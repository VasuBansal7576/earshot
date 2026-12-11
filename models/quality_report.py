#!/usr/bin/env python3
"""Append measured quality findings without rewriting accepted host timing evidence."""
import csv,json,hashlib,math,subprocess
from pathlib import Path
import numpy as np
from common import ROOT

def summary(records):
 groups={}
 for r in records:groups.setdefault((r['model'],r['checkpoint'],r['policy'],r['class']),[]).append(r)
 out=[]
 for keys,rs in groups.items():
  d=dict(zip(['model','checkpoint','policy','class'],keys));d['n']=len(rs)
  for metric in ['snr_i','si_snr_i','si_sdr_i']:
   vals=np.array([r[metric] for r in rs]);d[metric+'_mean']=float(vals.mean());d[metric+'_std']=float(vals.std());d[metric+'_min']=float(vals.min());d[metric+'_max']=float(vals.max());d[metric+'_negative_count']=int((vals<0).sum())
  out.append(d)
 return out

def main():
 q=ROOT/'out/quality';base=json.loads((q/'results.json').read_text());tuned=json.loads((q/'results-tuned.json').read_text());records=base+tuned;stats=summary(records)
 assert len(base)==960 and len(tuned)==240,(len(base),len(tuned))
 assert len(stats)==50 and all(r['n']==24 for r in stats)
 (q/'results-all.json').write_text(json.dumps(records,indent=2));(q/'summary-all.json').write_text(json.dumps(stats,indent=2))
 lookup={(r['model'],r['checkpoint'],r['policy'],r['class']):r for r in stats}
 rows=[]
 for model in ['big','big5']:
  for ck in ['best','last']:
   for policy in ['native','hot','rms','agc','agc_tuned']:
    s=lookup[(model,ck,policy,'speech')];a=lookup[(model,ck,policy,'siren')]
    rows.append(f'| {model} | {ck} | {policy} | {s["si_snr_i_mean"]:.2f} ± {s["si_snr_i_std"]:.2f} | {s["snr_i_mean"]:.2f} | {a["si_snr_i_mean"]:.2f} ± {a["si_snr_i_std"]:.2f} | {a["snr_i_mean"]:.2f} |')
 table='| Model | Weights | Input policy | Speech SI-SNRi dB | Speech SNRi dB | Siren SI-SNRi dB | Siren SNRi dB |\n|---|---|---|---:|---:|---:|---:|\n'+'\n'.join(rows)
 all_rows=[r for r in stats if r['class']=='all_active']
 alltable='| Weights | Policy | All active SI-SNRi dB | SNRi dB |\n|---|---|---:|---:|\n'+'\n'.join(f'| {r["checkpoint"]} | {r["policy"]} | {r["si_snr_i_mean"]:.2f} | {r["snr_i_mean"]:.2f} |' for r in all_rows)
 operational=max((r for r in stats if r['class']=='speech' and r['policy'] in ['agc','agc_tuned']),key=lambda r:r['si_snr_i_mean']);best=max((r for r in stats if r['class']=='speech'),key=lambda r:r['si_snr_i_mean'])
 demos=json.loads((ROOT/'out/demo/manifest.json').read_text());tuning=json.loads((q/'agc-tuning.json').read_text());parity=json.loads((q/'agc-c-parity-demo.json').read_text())
 demo_table='| Demo | Speech SI-SNRi / SNRi dB | WAV/MP3 folder |\n|---|---:|---|\n'+'\n'.join(f'| {d["title"]} | {d["scores"]["si_snr_i"]:.2f} / {d["scores"]["snr_i"]:.2f} | `out/demo/{d["demo"]:02}_{d["title"]}/` |' for d in demos)
 test=json.loads((q/'set/manifest.json').read_text());levels=[r['mixture_rms_dbfs'] for r in test];tuning_target=tuning['selected_target_rms']
 section=f'''\n## In-distribution quality\n
Measured 2026-12-11; supersedes the original hand-made-scene quality estimate. **Best observed causal setting on this test subset: {operational['model']}/{operational['checkpoint']}.pt with {operational['policy']}, mean speech SI-SNRi {operational['si_snr_i_mean']:.2f} dB and SNRi {operational['snr_i_mean']:.2f} dB over 24 mixtures.** Best mean speech SI-SNRi across all measured policies is {best['si_snr_i_mean']:.2f} dB ({best['model']}/{best['checkpoint']}, {best['policy']}); the offline RMS reference, if selected, is explicitly non-causal. The best observed model/checkpoint/policy row is selected after comparing this test subset and is therefore not an independent estimate of an optimised system. These are class-conditional subset results, not a reproduction of the complete paper benchmark.

### Data and exact match to the training recipe

Read `TRAINING_DISTRIBUTION.md` for the full source trace. The authors actually supply a **216,707,376-byte mini dataset**, and their README/paper explicitly declare code MIT. The initial report missed those declarations. Exact licence quotes and source identities are now in `PROVENANCE.md`.

Used their original `MisophoniaDataset` and `CIPICSimulator`, not hand-made delays/noise or the newer simplified YAML trainer. Kept the supplied test audio files and **9 held-out HRTF subjects**, native HRIR resampling/convolution, per-source LUFS normalization, original sorted target mapping, 16 kHz/5-second windows, 1–3 non-target interferers and 1 continuous TAU noise source. The only sampling change is a declared quota: **speech and siren occur in every mixture**, with 2, 3, 4 or 5 foreground classes (six examples each), additional classes drawn randomly. Fixed seeds 10000–10023 and explicit global NumPy seeding make the otherwise partly non-deterministic level draws reproducible. `out/quality/set/manifest.json` and each scene's metadata record original sources, HRTF subject/directions, exact loudness draws and levels. Mixture RMS ranges {min(levels):.2f} to {max(levels):.2f} dBFS, median {float(np.median(levels)):.2f} dBFS.

This is a **training-recipe-matched, class-stratified mini subset**, not the complete distribution. The mini has only one event file per class/split, at most 20 background categories and 10 noise recordings per split. Its test speech source is the short FSD50K child utterance `102965.wav`, repeatedly cropped/padded at different positions; 24 mixtures are not 24 independent speakers. There are no room BRIRs or added reverb in these checkpoint configs, only CIPIC HRTFs. The paper's prose says 1–2 interferers and 3–5-second event durations; packaged code uses 1–3 and crops/pads whole windows. Those differences are not concealed.

Eight **separate validation-split** scenes (seeds 9000–9007, different source files and validation HRTF subjects) were used for level calibration and four-candidate AGC selection. No test scores were used to select its target. Four validation candidates were 0.0015, 0.003, 0.0051717 and 0.008 RMS; 0.003 won for mean speech SI-SNRi on big/best.pt. Exact candidate/per-mixture scores: `out/quality/agc-tuning.json`.

### Measurements and paper comparison

All rows use both requested checkpoints with strict loading: big best/last and big5 best/last. Inference is original PyTorch; metrics are the **unmodified upstream `src/metrics/tse.py`** (`Metrics` and `compute_metrics_tse`). Report both SI-SNRi (zero mean) and SNRi; `results-all.json` also preserves SI-SDRi because upstream eval uses that function despite naming the paper figure SI-SNRi. Baseline is mean-of-ears mixture; target is the mean of the HRTF-filtered target ears. No fitted output gain, best time shift, permutation oracle or removed warmup interval. Means ± population SD across **24 entire five-second mixtures**; each mixture has weight one.

Policies:

- `native`: original per-source −50 LUFS noise, −45…−35 LUFS foreground, −50…−40 LUFS interferers, then HRTF/sum and only conditional peak attenuation.
- `hot`: same waveform multiplied by **20 (+26.02 dB)**, without AGC, to expose level sensitivity; float inference has no simulated ADC clipping. Predictions are returned to the common source amplitude for scoring.
- `rms`: whole-clip, offline RMS matching to the validation median **0.0051717**. This uses future samples and is a diagnostic reference, not the proposed streaming policy.
- `agc`: causal AGC target equal to that validation median.
- `agc_tuned`: same causal AGC with **{tuning_target:g} RMS** target, selected using validation quality only. No extra lookahead.

{table}

Five-output aggregate over **all active foreground classes**, averaged within each mixture using upstream matching:

{alltable}

All means, SDs, minima/maxima and negative-improvement counts are in `out/quality/summary-all.json`; 1,200 class/aggregate rows are in `results-all.json`, alongside original/tuned CSV files. For the best causal speech row, **{operational['si_snr_i_negative_count']}/24** have negative SI-SNR improvement, minimum **{operational['si_snr_i_min']:.2f} dB**. The mean must not be used to hide those failures. Validation quality tuning selected 0.003 RMS, but it did not outperform the simple validation-median target on the test set. This failure to generalize is retained in the tables; the final demos use their stated median-level policy rather than presenting the validation score as test performance. `check-*.wav` retains scene 0 outputs for policy/checkpoint inspection. The worst large/last median-AGC speech case is additionally rendered in `out/quality/failure-example/` as `mixture.wav`, `reference_speech.wav` and `extracted_speech.wav`, with common playback gain and original metadata; its SI-SNR improvement is negative despite positive SNR improvement.

Paper v3 Table 2 reports single-output SI-SNRi of **11.93, 11.10, 9.79 and 9.33 dB** for 2–5 foreground sources, and five-output values of **10.29, 10.27, 9.87 and 9.84 dB**. Those are averages over broad classes/2,000 test mixtures. Table 3 FiLM-all reports **12.26 dB SNRi / 10.16 dB SI-SNRi**. Our existing checkpoints use FiLM-all-except-first, and our speech+siren-biased mini pool has much smaller content diversity. Therefore this experiment does **not** establish ±1 dB reproduction of the paper, even when individual SNRi figures are similar. Merely attaining ~12 dB SNRi can mask suppression/distortion of a weak target, as the SI-SNRi/outlier results show.

### Simple streaming input-level policy

Implementation: **`agc.py` and allocation-free `agc.h`**. Process 96 samples/ear, same scalar gain for both ears. Initialize power to 0.1² and gain to 20·log10(target/0.1). For each block, use **previous-block state** to compute desired gain `20*log10(target/sqrt(max(power,1e-12)))`, clamp −60…+40 dB, smooth gain with a 0.5-second time constant and limit its slew to 12 dB/s. Apply gain, then update stereo mean-square power with a 0.5-second exponential smoother. Both exponential coefficients are `exp(-96/(16000*0.5))`. It has no event labels, future window, clip peak normalization or additional buffering.

After the neural step, restore gain using the **source timestamp's** gain, not the most recently processed input gain. The live wrapper's 64-sample shift needs an equally indexed gain FIFO. That timestamp alignment is implemented in the demo script. This is level conditioning for the model, not loudness fitting or a safety limiter.

The C header was compiled with Apple clang and compared with Python over **{parity['blocks']} real stereo blocks** at the final demo target {demos[0]['agc_target_rms']:g}: maximum gain difference **{parity['gain_max_abs']:.3g}**, output difference **{parity['audio_max_abs']:.3g}**. Reproducer: `verify_agc.py`. Main tables use the upstream full-waveform STFT framing; the actual 96-sample streaming demos are measured separately. A 64-zero prefix to unmodified upstream Net gives the same startup STFT grid as the streaming adapter; each final demo also checks that original-network comparison.

### Three actual ten-second listening demos

Final files are generated using **{demos[0]['model']}/{demos[0]['checkpoint']}.pt**, causal AGC at {demos[0]['agc_target_rms']:g} RMS, actual per-block PyTorch state, and three different LibriSpeech speakers. Use real CIPIC held-out subjects with a **predeclared frontal speech direction** for demo clarity; no search over spatial directions or test mixtures. The earlier `out/big.onnx` remains the accepted **best.pt** export; these final demos run original PyTorch **last.pt**, and no last.pt ONNX parity/timing is claimed. Speech/siren levels are −40 LUFS, background event −45 LUFS, ambience −50 LUFS before HRTF. All three A/B/C versions in a scene share one playback gain; outputs are not independently normalized to sound louder.

{demo_table}

Each folder contains exactly these requested alternatives, **10 seconds each**:

- `input_mix.wav` / `input_mix.mp3`
- `speech_only.wav` / `speech_only.mp3`
- `speech_plus_residual_minus20db.wav` / `.mp3`

WAVs are 16 kHz stereo PCM24; MP3 previews are **44.1 kHz**, 192 kb/s. `reference_speech.wav` is an additional ground-truth listening reference. `metadata.json` records source IDs, original creators/licences, full-stream metric results and common playback gain. The remix is `estimated_speech + 0.1*(original_mix-estimated_speech)`, applied to both ears; because speech is estimated, this is not a claim that every true interfering source is attenuated by precisely 20 dB. Source speech is duplicated to the two playback channels; spatial hearing is not preserved for that extracted track. No subjective listening-panel result is claimed.

Demos deliberately avoid the mini pool's TAU/MUSDB18/ESC package restrictions: LibriSpeech speech CC BY 4.0, FSD50K per-file CC BY 3.0 air conditioning/car passing/applause, CC0 siren by SamsterBirdies, and original CIPIC permission notice. `out/demo/README.md` supplies attribution and replay instructions. Their LibriSpeech sources and deliberately frontal placement make them demonstration scenes, not extra held-out paper-benchmark samples.

### Limits, failures and reproduction

GO for a **reviewable listening demonstration** using the supplied outputs and stated policy. No claim of full all-class paper reproduction, reliable siren extraction, preserved binaural localization, QNX quality/timing or a medically validated hearing aid. The original host ONNX/parity/timing results remain intact; this follow-up measures quality rather than re-running those benchmarks.

Observed setup failure: first original-source sampling hit librosa's first-use resampler/JIT **10-second timeout**, then upstream logged `audio.shape` on `None`, raising `AttributeError`. Kept `logs/quality-set-first-failure.log`; increasing only the adapter's resampling timeout to 120 seconds allowed the **same resampler and upstream generation** to complete. The raw downloader's underscore HF dataset URL failed; the documented hyphenated dataset URL succeeded. A discarded diagnostic command mistakenly imported nonexistent `src_placeholder` and produced `ModuleNotFoundError`; no measurement used it. Deprecation warnings from current TorchMetrics are retained in logs, not suppressed results. Dependencies and new asset hashes: `requirements-quality.lock.txt`, `QUALITY_SHA256SUMS.tsv`, `downloads/quality/urls.json`. Extra data downloads were ~240 MB plus modest dependencies, well below 3 GB; retained audio assets including the earlier archive are under 1 GB.

Commands from `models/` (the actual runs are logged):

```sh
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv pip install --python .venv/bin/python -r requirements-quality.lock.txt
.venv/bin/python fetch_quality.py --downloads-only
.venv/bin/python -c "import tarfile; tarfile.open('downloads/quality/mini.tar.gz').extractall('downloads/quality', filter='data')"
.venv/bin/python build_quality_set.py
.venv/bin/python build_quality_set.py --count 8 --split val --start-seed 9000 --tag calibration
.venv/bin/python fetch_quality.py
.venv/bin/python quality_eval.py > logs/quality-eval.log 2>&1
.venv/bin/python tune_agc.py > logs/agc-tuning.log 2>&1
.venv/bin/python quality_eval.py --tag tuned --policies agc_tuned --target-rms {tuning_target:g} > logs/quality-eval-tuned.log 2>&1
.venv/bin/python verify_agc.py --target-rms {demos[0]['agc_target_rms']:g}
.venv/bin/python demo_quality.py --model {demos[0]['model']} --checkpoint {demos[0]['checkpoint']} --target-rms {demos[0]['agc_target_rms']:g} > logs/quality-demo-final.log 2>&1
.venv/bin/python inspect_quality_failure.py
.venv/bin/python quality_report.py
```

`fetch_quality.py --downloads-only` fetches assets before generation; the second call adds the licence ledger. Use the full sequence in `QUALITY_REPRODUCE.sh`, which handles staging in the right order. No commit was made. Files remain under `models/`.
'''
 report=ROOT/'REPORT.md';s=report.read_text().split('\n## In-distribution quality\n')[0];report.write_text(s.rstrip()+'\n'+section)
 demo_readme='# Listening demos and attribution\n\nThree different speakers and background scenes, 10 seconds per alternative. Compare input_mix, speech_only and speech_plus_residual_minus20db, using the same player volume. WAVs 16 kHz stereo PCM24; MP3 previews 44.1 kHz, 192 kb/s. Ground-truth mono speech is reference_speech.wav. Each scene shares a common playback gain; no independently boosted output.\n\n'+demo_table+'\n\nGenerated by `models/demo_quality.py` using actual streaming state, slow causal AGC, and the model/checkpoint stated in each metadata.json. The model outputs mono speech duplicated for playback, not spatially preserved speech. The remix retains 0.1 of the estimated residual; the neural estimate is imperfect.\n\nAttribution:\n\n- LibriSpeech © 2014 Vassil Panayotov, CC BY 4.0, https://www.openslr.org/12/ . Original archive-member filenames in each metadata.json; modified by cropping, loudness adjustment, CIPIC convolution, mixing and model processing.\n- CIPIC © 2001 The Regents of the University of California. All Rights Reserved. Permission covers educational, research and commercial use with copyright retention. Full notice copied as CIPIC-NOTICE.txt.\n- FSD50K curated dataset: Fonseca, Favory, Pons, Font and Serra, CC BY 4.0. Individual files retain the original creators/licences below; modified by resampling, cropping/padding, loudness adjustment, HRTF convolution, mixing and model processing.\n'
 credits={}
 for d in demos:
  for fid,meta in d['licences']['FSD50K'].items():credits[fid]=meta
 for fid,meta in sorted(credits.items()):demo_readme+=f'- {meta["title"]} by {meta["uploader"]}, Freesound {fid}, https://freesound.org/s/{fid}/ ; {meta["license"]}\n'
 (ROOT/'out/demo/README.md').write_text(demo_readme);(ROOT/'out/demo/CIPIC-NOTICE.txt').write_text((ROOT/'downloads/quality/CIPIC-read_me.txt').read_text())
 # New hashes are separate from the accepted original host probe manifest.
 files=[ROOT/'downloads/big5/checkpoints/last.pt',ROOT/'TRAINING_DISTRIBUTION.md',ROOT/'requirements-quality.lock.txt',ROOT/'REPORT.md',ROOT/'PROVENANCE.md',ROOT/'failures.md']
 for folder in ['downloads/quality','out/quality','out/demo']:
  files += [p for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix!='.html']
 files += [ROOT/name for name in ['agc.py','agc.h','verify_agc.c','verify_agc.py','build_quality_set.py','quality_eval.py','tune_agc.py','demo_quality.py','fetch_quality.py','quality_report.py','QUALITY_REPRODUCE.sh','inspect_quality_failure.py']]
 with (ROOT/'QUALITY_SHA256SUMS.tsv').open('w') as f:
  f.write('path\tbytes\tsha256\n')
  for p in sorted(set(files)):
   h=hashlib.sha256()
   with p.open('rb') as src:
    for b in iter(lambda:src.read(1024*1024),b''):h.update(b)
   f.write(f'{p.relative_to(ROOT)}\t{p.stat().st_size}\t{h.hexdigest()}\n')
 # A finished chart will be previewed/rendered after this script runs.
 data=json.dumps(stats)
 html='''<!doctype html><html><head><meta charset="utf-8"><style>:root{font-family:var(--font-sans);color:var(--foreground)}body{margin:0}h3{font-size:16px;margin:10px 0}p{font-size:13px;color:var(--muted-foreground)}label{font-size:13px;margin-right:12px}select{font:inherit;background:var(--secondary);color:var(--foreground);border:1px solid var(--border);border-radius:5px;padding:4px}svg{width:100%;height:270px}text{fill:var(--foreground);font:12px var(--font-sans)}.axis{stroke:var(--border)}.zero{stroke:var(--foreground);stroke-dasharray:3 3}.bar{fill:var(--chart-1)}.tuned{fill:var(--chart-2)}.note{font-size:12px}</style></head><body><h3>Aurchestra extraction quality · 24 mixtures</h3><p>Mean improvement in dB · supplied source pool and held-out CIPIC subjects</p><label>Model <select id="model"><option>big</option><option>big5</option></select></label><label>Weights <select id="checkpoint"><option>best</option><option>last</option></select></label><label>Target <select id="klass"><option>speech</option><option>siren</option></select></label><label>Metric <select id="metric"><option value="si_snr_i_mean">SI-SNRi</option><option value="snr_i_mean">SNRi</option></select></label><svg id="plot" viewBox="0 0 650 270" role="img" aria-label="Quality by input policy"></svg><p class="note">Offline RMS uses future samples. Tuned AGC uses previous-block state only. Small source pool; this does not establish full paper reproduction.</p><script>const data='''+data+''';const labels={native:'Training levels',hot:'Louder input ×20',rms:'Offline RMS',agc:'AGC · median level',agc_tuned:'AGC · validation tuned'};function draw(){const rs=data.filter(r=>r.model===model.value&&r.checkpoint===checkpoint.value&&r.class===klass.value);const key=metric.value;let lo=Math.min(0,...rs.map(r=>r[key]))-1,hi=Math.max(1,...rs.map(r=>r[key]))+1;const scale=v=>170+(v-lo)/(hi-lo)*420;let s='';for(let k=0;k<5;k++){const v=lo+(hi-lo)*k/4,x=scale(v);s+=`<line class="axis" x1="${x}" y1="12" x2="${x}" y2="235"/><text x="${x}" y="257" text-anchor="middle">${v.toFixed(1)}</text>`}s+=`<line class="zero" x1="${scale(0)}" y1="10" x2="${scale(0)}" y2="235"/>`;rs.forEach((r,i)=>{const y=18+i*44,v=r[key],x=Math.min(scale(0),scale(v)),w=Math.abs(scale(v)-scale(0));s+=`<text x="160" y="${y+18}" text-anchor="end">${labels[r.policy]}</text><rect class="${r.policy==='agc_tuned'?'tuned':'bar'}" x="${x}" y="${y}" width="${w}" height="26" rx="3"><title>${v.toFixed(2)} dB; n=24</title></rect><text x="${Math.max(scale(0),scale(v))+6}" y="${y+18}">${v.toFixed(2)}</text>`});plot.innerHTML=s}for(const el of document.querySelectorAll('select'))el.onchange=draw;draw();</script></body></html>'''
 (q/'quality-comparison.html').write_text(html)
 print(json.dumps({'best_causal':operational,'best_any_policy':best,'demo_model':demos[0]['model'],'demo_checkpoint':demos[0]['checkpoint'],'records':len(records)},indent=2))
if __name__=='__main__':main()
