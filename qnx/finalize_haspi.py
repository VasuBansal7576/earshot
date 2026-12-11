#!/usr/bin/env python3
"""Verify the scoring handoff, document runtime diagnostics, then release the marker."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bridge'))
import capture_haspi as b

def main():
    subprocess.run([sys.executable,str(ROOT/'bridge/summarize_haspi_captures.py')],check=True,stdout=subprocess.DEVNULL)
    paths=[Path(p) for p in json.loads((b.DEST/'index.json').read_text())]
    canonical=set(paths);metas=[]
    for p in paths:
        m=json.loads(p.read_text())
        assert m['capture_retry_count']<=2
        assert isinstance(m['host_contention_suspected'],bool)
        assert m['exclude_from_haspi']==bool(m['host_repeat_before_end_count'])
        x,_=sf.read(p.parent/'in.wav',dtype='float32',always_2d=True)
        source,_=sf.read(m['scene_path'],dtype='float32',always_2d=True)
        assert np.array_equal(x,source)
        assert sf.info(p.parent/'out.wav').frames==len(x)
        metas.append(m)
    for p in b.DEST.glob('**/meta.json'):
        if p in canonical:continue
        m=json.loads(p.read_text());m['exclude_from_haspi']=True
        m['exclude_from_haspi_reason']='Auxiliary calibration, timing probe, or superseded capture. Score only paths in score_index.json.'
        b.save(p,m)
    manifest=json.loads((b.DEST/'instrumented-build-manifest.json').read_text());deployed={}
    with tempfile.TemporaryDirectory(prefix='earshot-final-hashes-') as temp:
        for name,want in manifest.items():
            path=Path(name)
            if path.parent!=Path('qnx/build/real-real-ort') or not path.name.startswith('earshot-'):continue
            target=Path(temp)/path.name
            subprocess.run(b.SCP+['root@127.0.0.1:/data/earshot/'+path.name,str(target)],check=True,capture_output=True)
            actual=hashlib.sha256(target.read_bytes()).hexdigest();assert actual==want
            deployed[path.name]=dict(sha256=actual,matches_manifest=True)
    b.save(b.DEST/'deployed-binary-hashes-instrumented.json',deployed)
    cafe=json.loads((b.DEST/'cafe/ai_moderate/meta.json').read_text())
    probe=json.loads((b.DEST/'_quiet_probe/ai_moderate/meta.json').read_text())
    quiet_log=(ROOT/'qnx/logs/haspi-quiet-probe.log').read_text()
    check=next(line.split() for line in quiet_log.splitlines() if line.startswith('QUIET_CHECK'))
    probe['pre_capture_low_load_wait']=dict(criterion='Three consecutive two-second samples with non-QEMU CPU below40%',maximum_seconds=180,achieved=int(check[1])>=3,final_non_qemu_cpu_percent=float(check[2]))
    b.save(b.DEST/'_quiet_probe/ai_moderate/meta.json',probe)
    overhead=json.loads((b.DEST/'instrumentation-overhead.json').read_text())
    summary=json.loads((b.DEST/'summary.json').read_text())
    diagnostic=dict(cafe=cafe,quiet_probe=probe,overhead=overhead)
    evidence=ROOT/'qnx/evidence/haspi';evidence.mkdir(parents=True,exist_ok=True)
    b.save(evidence/'runtime-diagnostics.json',diagnostic)
    b.save(evidence/'summary.json',summary)
    # Scientific application timing figure; no hearing-quality score is computed.
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(11,4),layout='constrained')
    rows=[json.loads(line) for line in (b.DEST/'cafe/ai_moderate/workers.jsonl').read_text().splitlines()]
    for name,color in [('BIG','#247b8c'),('SMALL','#d1892b')]:
        durations=np.sort([(r['step_end_ns']-r['step_begin_ns'])/1e6 for r in rows if r['worker']==name])
        axes[0].plot(durations,np.arange(1,len(durations)+1)/len(durations),label=name,color=color)
    axes[0].axvline(6,color='#c44949',ls='--',label='Source deadline budget')
    axes[0].set(xlabel='ai_step wall elapsed (ms)',ylabel='Fraction of completed steps',xlim=(0,14),ylim=(0,1.01),title='Canonical café moderate · real workers')
    axes[0].legend();axes[0].grid(alpha=.15)
    before,after=overhead['before'],overhead['after'];x=np.arange(2)
    axes[1].bar(x-.18,[before['median_output_work_ms']*1000,before['output_work_ms_p99']*1000],width=.36,label='Before diagnostics',color='#929ba4')
    axes[1].bar(x+.18,[after['median_output_work_ms']*1000,after['output_work_ms_p99']*1000],width=.36,label='After diagnostics',color='#247b8c')
    axes[1].set(xticks=x,xticklabels=['Median','p99'],ylabel='Output handler work (µs)',title='Sequential matched café runs')
    axes[1].legend();axes[1].grid(axis='y',alpha=.15)
    fig.suptitle('Earshot application timing · QEMU/HVF test setup · no playback')
    plot=ROOT/'qnx/screens/haspi-timing-diagnostics.png';fig.savefig(plot,dpi=160)
    report=ROOT/'qnx/HASPI_CAPTURE_REPORT.md'
    with report.open('a') as f:
        f.write('\n\n## Alignment retries and scoring handoff\n\n')
        f.write(f"Canonical captures: {len(metas)}; eligible: {sum(not m['exclude_from_haspi'] for m in metas)}; excluded: {sum(m['exclude_from_haspi'] for m in metas)}. Every eligible capture has **zero midstream host-repeat ticks**. A single untransmitted final-sequence repeat is tracked separately and does not alter returned samples. At most two retries were allowed per condition. Prior attempts remain under `_superseded/` with `exclude_from_haspi=true`. All auxiliary calibration/probe captures are also excluded. **Use score_index.json**, which enumerates eligible canonical metadata only. No HASPI was computed.\n\n")
        f.write('Every canonical meta contains `host_contention_suspected`, `capture_retry_count`, `exclude_from_haspi`, and an exclusion reason where applicable. The contention flag is a diagnostic suspicion: initial >5% fallback or midstream starvation, or median sampled non-QEMU host CPU ≥40% during re-capture. macOS percentages sum across processes, with100% representing one core. This heuristic does not establish causality or CPU saturation.\n\n')
        f.write('## Diagnostic-only instrumentation\n\n')
        f.write('The shipping runtime now records monotonic timestamps around ai_step, each candidate\'s availability/deadline status, and a low-priority worker-result trace including late completions. Scheduling priorities/masks, core archive, models, fitting and ladder decisions were unchanged. The internal shared-memory version is0x45530302; TCP wire format is unchanged. Original and instrumented build manifests are separate; each canonical meta points to its actual build. All10 currently deployed binary hashes match the instrumented manifest.\n\n')
        f.write(f"Matched café output slack p99: **{before['slack_ms_p99']:.6f} → {after['slack_ms_p99']:.6f}ms**. Output work p99: **{before['output_work_ms_p99']*1000:.3f} → {after['output_work_ms_p99']*1000:.3f}µs**; median **{before['median_output_work_ms']*1000:.3f} → {after['median_output_work_ms']*1000:.3f}µs**. The added work is negligible relative to6ms at this observed resolution; sequential runs with varying host state do not isolate causal overhead. These are Earshot application measurements, not an OS benchmark.\n\n")
        f.write('## Café timing and step-down reasons\n\n')
        for label,m in [('Canonical scoring run',cafe),('Separate café probe after bounded low-load wait (quiet not guaranteed)',probe)]:
            f.write(f"**{label}:** ladder {m['ladder_step_histogram']}; midstream repeats {m['host_repeat_before_end_count']}; host samples {m['host_non_qemu_cpu_percent']}; contention suspected={m['host_contention_suspected']}.\n\n")
            for worker,t in m['worker_timing'].items():
                f.write(f"- {worker} ai_step wall p99={t['step_wall_ms']['p99']:.6f}ms, max={t['step_wall_ms']['max']:.6f}ms; source→step-start p99={t['input_to_step_begin_ms']['p99']:.6f}ms; source→ready p99={t['input_to_ready_ms']['p99']:.6f}ms.\n")
            f.write('\nStep-down reasons: '+json.dumps(m['step_down_reasons'])+'. Per-event classification is in `step_down_events.jsonl`; raw candidate statuses remain in `trace.jsonl`, with eventual timings in `workers.jsonl`.\n\n')
        f.write('The observed application-boundary causes are missing publication at output decision and completion after the fixed source deadline. Safety episodes override audible mixer content but **do not select the ladder source**. ai_step wall duration includes preemption and ORT waits; source→ready also includes wake-up, state reset, AGC and publication. These traces do not isolate host vCPU scheduling from guest scheduling or model compute. A quiet snapshot before capture did not guarantee continuously quiet host activity; retain the host CPU fields rather than claim the scorer was the sole cause. No performance fix was attempted.\n\n')
        f.write(f'Plot: `{plot}`.\n\n![Earshot application timing](screens/haspi-timing-diagnostics.png)\n')
    marker=dict(completed_unix=time.time(),canonical_captures=len(metas),eligible_captures=sum(not m['exclude_from_haspi'] for m in metas),excluded_captures=sum(m['exclude_from_haspi'] for m in metas),score_index=str(b.DEST/'score_index.json'),score_index_sha256=hashlib.sha256((b.DEST/'score_index.json').read_bytes()).hexdigest(),no_playback=True,haspi_computed=False)
    temporary=b.DEST/'.CAPTURE_DONE.tmp';b.save(temporary,marker);temporary.replace(b.DEST/'CAPTURE_DONE')
    print(json.dumps(marker,indent=2));print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
