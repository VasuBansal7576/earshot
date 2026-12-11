#!/usr/bin/env python3
"""Re-capture >5% fallback conditions, with approved timing-only diagnostics."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import threading
import time

import numpy as np
import capture_haspi as b

ROOT,DEST=b.ROOT,b.DEST
samples=[]
stop=threading.Event()

def sample_host():
    text=subprocess.check_output(['ps','-axo','pid,ppid,%cpu,comm'],text=True)
    rows=[]
    for line in text.splitlines()[1:]:
        fields=line.strip().split(None,3)
        if len(fields)==4:
            rows.append(dict(pid=int(fields[0]),ppid=int(fields[1]),cpu=float(fields[2]),command=fields[3]))
    other=sum(r['cpu'] for r in rows if 'qemu-system-aarch64' not in r['command'] and r['command']!='/bin/ps')
    result=dict(unix=time.time(),non_qemu_cpu_percent=other,processes=sorted(rows,key=lambda r:-r['cpu'])[:15])
    samples.append(result)
    with (DEST/'host-monitor.jsonl').open('a') as f:f.write(json.dumps(result)+'\n')
    return result

def monitor():
    while not stop.is_set():
        sample_host();stop.wait(2)

def finish(phase,calibration,index):
    b.finish_phase(phase,calibration)
    b.save(DEST/'index.json',index)

def main():
    started=time.monotonic()
    index=json.loads((DEST/'index.json').read_text());assert len(index)==78
    calibration={f:json.loads((DEST/'_calibration'/f'raw_{f}'/'meta.json').read_text()) for f in b.FITS}
    suspects=[]
    for path in map(Path,index):
        m=json.loads(path.read_text());hist=m['ladder_step_histogram']
        share=(hist['RAW']+hist['SMALL'])/sum(hist.values())
        m['host_contention_suspected']=bool(m['ai_enabled'] and share>.05)
        m['host_contention_suspected_reason']='Initial capture fallback >5%; suspicion only, not causal attribution.' if m['host_contention_suspected'] else 'No >5% fallback signal in initial capture; absence of contention is not proven.'
        b.save(path,m)
        if m['host_contention_suspected']:suspects.append(path)
    print('RECAPTURE CONDITIONS',len(suspects),[str(p.parent.relative_to(DEST)) for p in suspects],flush=True)
    # A bounded wait for ordinary host background activity to settle. Never kill
    # unrelated applications/services or change their priorities.
    quiet=0
    for _ in range(90):
        s=sample_host();quiet=quiet+1 if s['non_qemu_cpu_percent']<40 else 0
        if quiet>=3:break
        time.sleep(2)
    print('HOST QUIET OBSERVATIONS',quiet,'latest non-QEMU CPU',s['non_qemu_cpu_percent'],flush=True)
    threading.Thread(target=monitor,daemon=True).start()
    try:
        baseline=b.capture('_instrumentation_baseline',ROOT/'world/out/cafe/mix_binaural.wav','moderate','cafe','ai')
        finish('baseline',calibration,index)
        original=ROOT/'qnx/build/pre-instrumentation';original.mkdir(exist_ok=True)
        build=ROOT/'qnx/build/real-real-ort'
        for p in list(build.glob('earshot-*'))+[build/'core.a']:
            shutil.copy2(p,original/p.name)
        print('BUILD DIAGNOSTICS',flush=True)
        with (ROOT/'qnx/logs/haspi-instrumentation-build.log').open('w') as log:
            subprocess.run(['make','-C',str(ROOT/'qnx'),'qnx','PIPELINE=real','SAFETY=real','AI=ort'],check=True,stdout=log,stderr=subprocess.STDOUT,timeout=300)
        assert hashlib.sha256((original/'core.a').read_bytes()).digest()==hashlib.sha256((build/'core.a').read_bytes()).digest()
        paths=list((ROOT/'qnx/include').glob('*.h'))+list((ROOT/'qnx/src').glob('*.[ch]'))+list(build.glob('earshot-*'))+[build/'core.a']
        manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        manifest['change']='Diagnostic-only worker ai_step timestamps, both candidate statuses, low-priority worker-result trace drain. Same core/model/scheduling/ladder decisions.'
        manifest['base_shipping_manifest']=str(DEST/'build-manifest.json')
        b.save(DEST/'instrumented-build-manifest.json',manifest)
        b.remote('/data/earshot/stop.sh')
        subprocess.run(b.SCP+[str(p) for p in build.glob('earshot-*')]+['root@127.0.0.1:/data/earshot/'],check=True,capture_output=True,timeout=30)
        b.remote('/data/earshot/start.sh')
        # The requested cafe result doubles as a matched diagnostic-overhead run.
        cafe=DEST/'cafe/ai_moderate/meta.json'
        if cafe not in suspects:suspects.insert(0,cafe)
        for number,path in enumerate(suspects):
            if time.monotonic()-started>3300:raise RuntimeError('Instrumentation/re-capture timebox nearly exhausted')
            old=json.loads(path.read_text());folder=path.parent
            archived=DEST/'_superseded'/old['scene']/old['condition'];archived.parent.mkdir(parents=True,exist_ok=True)
            shutil.move(str(folder),str(archived))
            m=b.capture(old['scene'],Path(old['scene_path']),old['fit'],old['preset'],'ai')
            finish(f'recheck-{number}',calibration,index)
            m['supersedes_meta']=str(archived/'meta.json')
            m['build_manifest']=str(DEST/'instrumented-build-manifest.json')
            related=[s for s in samples if m['wall_start_unix']<=s['unix']<=m['wall_start_unix']+m['wall_duration_s']]
            m['host_non_qemu_cpu_percent']=dict(median=float(np.median([s['non_qemu_cpu_percent'] for s in related])) if related else None,max=max((s['non_qemu_cpu_percent'] for s in related),default=None),definition='Sum of macOS ps recent per-process CPU percentages excluding QEMU; 100% is one host core. Not a scheduling-interference measurement.')
            m['host_contention_suspected']=bool(related and np.median([s['non_qemu_cpu_percent'] for s in related])>=40)
            m['host_contention_suspected_reason']='Scorer paused; bounded host-process observations stored in host-monitor.jsonl. Flag true if median non-QEMU CPU >=40%; this heuristic does not prove causality.'
            time.sleep(.2)
            workerfile=folder/'workers.jsonl'
            subprocess.run(b.SCP+['root@127.0.0.1:/data/earshot/trace.jsonl.workers.jsonl',str(workerfile)],check=True,capture_output=True)
            rows=[json.loads(line) for line in (folder/'trace.jsonl').read_text().splitlines()]
            sent=[r for r in rows if not r['host_repeat']];arrivals={r['arrival_ns'] for r in sent}
            all_workers=[json.loads(line) for line in workerfile.read_text().splitlines()]
            assert not any(r.get('observer_overrun') for r in all_workers)
            workers=[r for r in all_workers if r['arrival_ns'] in arrivals]
            with workerfile.open('w') as f:
                for r in workers:f.write(json.dumps(r,separators=(',',':'))+'\n')
            timing={};lookup={(r['worker'],r['arrival_ns']):r for r in workers}
            for name in ['BIG','SMALL']:
                own=[r for r in workers if r['worker']==name]
                durations=[(r['step_end_ns']-r['step_begin_ns'])/1e6 for r in own]
                timing[name]=dict(records=len(own),step_wall_ms_p50=float(np.percentile(durations,50)),step_wall_ms_p99=float(np.percentile(durations,99)),step_wall_ms_max=max(durations),source_to_ready_ms_p99=float(np.percentile([(r['ready_ns']-r['arrival_ns'])/1e6 for r in own],99)))
            reasons=Counter()
            for r in sent:
                if r['ladder']==2:continue
                if r['big_status']==2:reason='BIG result present but timestamp after deadline'
                elif r['big_status']==0:
                    eventual=lookup.get(('BIG',r['arrival_ns']))
                    reason=('BIG absent at decision; later completed after deadline' if eventual and eventual['ready_ns']>r['arrival_ns']+6000000 else 'BIG absent at decision; eventual timely timestamp but not published at read' if eventual else 'BIG absent at decision; no result observed (skipped or failed)')
                else:reason='BIG on-time present; unexpected ladder mismatch'
                reasons[reason]+=1
            m['worker_timing']=timing;m['step_down_reasons']=dict(reasons)
            m['timing_definition']='CLOCK_MONOTONIC wall elapsed strictly around ai_step; includes scheduling/preemption/ORT waits, excludes AGC, reset and gain restoration. Worker-result trace includes late computations.'
            b.save(path,m)
            print('RECAPTURED',old['scene'],old['condition'],m['ladder_step_histogram'],'worker timing',timing,'reasons',dict(reasons),flush=True)
        new=json.loads(cafe.read_text())
        def slack(folder):
            rows=[json.loads(line) for line in (folder/'trace.jsonl').read_text().splitlines()]
            values=np.array([r['slack_ms'] for r in rows if not r['host_repeat']])
            return dict(slack_ms_p99=float(np.percentile(values,99)),slack_ms_p01=float(np.percentile(values,1)),output_work_ms_p99=float(np.percentile(6-values,99)),median_output_work_ms=float(np.median(6-values)))
        overhead=dict(before=slack(DEST/'_instrumentation_baseline/ai_moderate'),after=slack(cafe.parent),matched_scene='cafe',fit='moderate',preset='cafe',interpretation='Sequential application-level wall-time observations; host state can vary, so this is not isolated causal cost or a QNX benchmark.')
        b.save(DEST/'instrumentation-overhead.json',overhead)
        print('OVERHEAD',overhead,flush=True)
        b.remote('echo cafe > /dev/earshot/preset; echo moderate > /dev/earshot/fit')
        print('RECAPTURES COMPLETE',flush=True)
    finally:
        stop.set()

if __name__=='__main__':main()
