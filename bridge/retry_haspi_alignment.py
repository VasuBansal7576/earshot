#!/usr/bin/env python3
"""Enforce zero midstream host repeats, with at most two retries per condition."""
import json
from pathlib import Path
import shutil
import subprocess
import threading
import time

import numpy as np
import capture_haspi as b
import recheck_haspi_captures as host
from haspi_diagnostics import diagnostics

def main():
    root=b.DEST;index=json.loads((root/'index.json').read_text())
    calibration={fit:json.loads((root/'_calibration'/f'raw_{fit}'/'meta.json').read_text()) for fit in b.FITS}
    threading.Thread(target=host.monitor,daemon=True).start()
    try:
        for location in index:
            path=Path(location);m=json.loads(path.read_text());folder=path.parent
            diagnostics(folder,m)
            retries=m.get('capture_retry_count',int('supersedes_meta' in m))
            if m['host_repeat_before_end_count'] and not m.get('host_contention_suspected'):
                m['host_contention_suspected']=True;m['host_contention_suspected_reason']='Observed midstream host bridge starvation; does not identify the responsible host process.'
            while m['host_repeat_before_end_count'] and retries<2:
                retries+=1
                print('ALIGNMENT RETRY',m['scene'],m['condition'],retries,'previous midstream repeats',m['host_repeat_before_end_count'],flush=True)
                b.save(path,m)
                archive=root/'_superseded'/m['scene']/f"{m['condition']}-before-retry{retries}"
                archive.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(folder),str(archive))
                enabled=m['ai_enabled']
                if not enabled:b.workers(False)
                try:
                    new=b.capture(m['scene'],Path(m['scene_path']),m['fit'],m['preset'],'ai' if enabled else 'raw')
                    b.finish_phase(f'alignment-{m["scene"]}-{retries}',calibration)
                    b.save(root/'index.json',index)
                    time.sleep(.2)
                    subprocess.run(b.SCP+['root@127.0.0.1:/data/earshot/trace.jsonl.workers.jsonl',str(folder/'workers.jsonl')],check=True,capture_output=True)
                finally:
                    if not enabled:b.workers(True)
                new['supersedes_meta']=str(archive/'meta.json');new['capture_retry_count']=retries
                new['build_manifest']=str(root/'instrumented-build-manifest.json')
                observations=[s for s in host.samples if new['wall_start_unix']<=s['unix']<=new['wall_start_unix']+new['wall_duration_s']]
                cpu=[s['non_qemu_cpu_percent'] for s in observations]
                new['host_non_qemu_cpu_percent']=dict(median=float(np.median(cpu)) if cpu else None,max=max(cpu) if cpu else None)
                new['host_contention_suspected']=bool(cpu and np.median(cpu)>=40)
                new['host_contention_suspected_reason']='Scorer paused; host-monitor.jsonl sampled. Flag if median non-QEMU CPU >=40% or if midstream repeats remain; suspicion is not causal proof.'
                diagnostics(folder,new)
                new['host_contention_suspected']|=bool(new['host_repeat_before_end_count'])
                m=new
                print('ALIGNMENT RESULT',m['scene'],m['condition'],'midstream repeats',m['host_repeat_before_end_count'],'ladder',m['ladder_step_histogram'],flush=True)
            m['capture_retry_count']=retries
            m.setdefault('host_contention_suspected',False)
            m['exclude_from_haspi']=bool(m['host_repeat_before_end_count'])
            m['exclude_from_haspi_reason']='Midstream host-repeat processing advanced DSP state outside the source-indexed captured stream; alignment is corrupted after two retries.' if m['exclude_from_haspi'] else None
            b.save(path,m)
        b.remote('echo cafe > /dev/earshot/preset; echo moderate > /dev/earshot/fit')
        print('ALIGNMENT CHECK COMPLETE',flush=True)
    finally:
        host.stop.set()

if __name__=='__main__':main()
