"""Record a paced 105k-block stream and up to 100k completed steps per worker."""
import gzip,json,subprocess,time,sys
from pathlib import Path
from collections import defaultdict
import numpy as np
from acceptance import SSH,ROOT,stats

D=ROOT/'bridge/out/field-timing'
E=ROOT/'docs/evidence/field'
def remote(cmd):
    return subprocess.check_output(SSH+[cmd],timeout=45)
def timing(x):
    return dict(n=len(x),**dict(zip(['median_ms','p99_ms','max_ms'],(np.percentile(x,[50,99,100])/1e6).tolist()))) if x else dict(n=0)
def analyze(start):
    durations=defaultdict(list)
    times=defaultdict(list)
    ladders=defaultdict(list)
    seen=set()
    safety=[];repeats=0;unstamped=0
    for name in ['trace.jsonl.workers.jsonl','trace.jsonl']:
        parts=[]
        for suffix in ['.previous','']:
            path=name+suffix
            data=remote('cd /data/earshot && if test -f '+path+'; then cat '+path+'; fi')
            if not data:continue
            with gzip.open(D/(path+'.gz'),'wb') as f:f.write(data)
            parts.append(data.splitlines())
        if len(parts)==2 and parts[1] and json.loads(parts[1][0]).get('id')==1:
            parts=parts[-1:]
        for part in parts:
            for line in part:
                b=json.loads(line)
                if b.get('id',0)<=start:continue
                if 'worker' in b:
                    key=(b['worker'],b['id'])
                    if key in seen:continue
                    seen.add(key)
                    durations[b['worker']].append(b['step_end_ns']-b['step_begin_ns'])
                    times[b['worker']].append(b['ready_ns']-b['arrival_ns'])
                elif b['host_repeat']:
                    repeats+=1
                else:
                    if b.get('safety_ready_ns',0):safety.append(b['safety_ready_ns']-b['arrival_ns'])
                    else:unstamped+=1
                    ladders[['RAW','SMALL','BIG'][b['ladder']]].append(b['finish_ns']-b['arrival_ns'])
    report={'model_compute':{k:timing(v[:100000]) for k,v in durations.items()},
            'arrival_to_worker_ready':{k:timing(v) for k,v in times.items()},
            'arrival_to_output_finish':{k:timing(v) for k,v in ladders.items()}}
    report.update(safety=timing(safety),unstamped_safety=unstamped,repeats_excluded=repeats)
    capture=json.loads((D/'summary.json').read_text())
    report['stream']={k:capture[k] for k in ['received','silent_blocks','seq_errors','host_round_trip_ms','host_return_interval_ms']}
    assert sum(len(v) for v in ladders.values())==capture['received']
    (E/'timing.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)
def run():
    if D.exists():D.rename(D.with_name('field-timing-'+str(time.time_ns())))
    D.mkdir(parents=True,exist_ok=False)
    remote('echo off >/dev/earshot/tracks; echo cafe >/dev/earshot/preset; echo normal >/dev/earshot/fit')
    start=stats()['blocks']
    (D/'start').write_text(str(start))
    proc=subprocess.Popen([sys.executable,ROOT/'bridge/earshot_world.py','--seconds','630','--no-play','--scene','talk_with_friend','--capture',D],stdout=(D/'bridge.log').open('w'))
    time.sleep(3)
    remote('tracelogger -n 220 -f /dev/shmem/earshot-trace.kev')
    (D/'scheduler.kev').write_bytes(remote('cat /dev/shmem/earshot-trace.kev'))
    if proc.wait():raise RuntimeError('capture failed')
    time.sleep(.2)
    analyze(start)
if __name__=='__main__':run()
