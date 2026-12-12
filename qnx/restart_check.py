"""Validate PID ownership, first submission after warm-up, and the actual return to BIG."""
import hashlib,json,re,subprocess,sys,time
from pathlib import Path
import numpy as np
import soundfile as sf
from acceptance import ROOT,SSH,stats
from source_trace import source_rows
D=ROOT/'bridge/out/plms-restarts'
E=ROOT/'docs/evidence/revision'
def guest(cmd):
    return subprocess.check_output(SSH+['cd /data/earshot && '+cmd],text=True,timeout=12)
def worker():
    txt=guest('LD_LIBRARY_PATH=/data/earshot/plms/usr/lib:/proc/boot:/system/lib ./plms/usr/sbin/plmsctrl -i earshot-plms listall')
    match=re.search(r'speech_big\s+STARTED\s+(\d+)',txt)
    if not match:raise RuntimeError(txt)
    return int(match[1])
def main():
    guest('echo off >/dev/earshot/tracks;echo cafe >/dev/earshot/preset;echo normal >/dev/earshot/fit')
    before=stats()
    assert before['ai_pid']==worker()
    digest=hashlib.sha256((ROOT/'qnx/workers.plms').read_bytes()).hexdigest()
    assert digest==hashlib.sha256(guest('cat workers.plms').encode()).hexdigest()
    subprocess.run([sys.executable,ROOT/'qnx/acceptance.py','--name',D.name,'--seconds','66','--kills','20'],check=True,stdout=(D.parent/'plms-check.log').open('w'))
    after=stats()
    records=json.loads((D/'kills.json').read_text())
    assert len(records)==20 and records[-1]['new_pid']==worker()==after['ai_pid']
    assert after['restarts']-before['restarts']==20
    logs=guest('grep "^warmed " logs/earshot-supervisor.log')
    warm={int(pid):(int(seq),int(ns)) for pid,seq,ns in re.findall(r'warmed pid=(\d+) seq=(\d+) ticks=4 ready_ns=(\d+)',logs)}
    lines=guest('if test -s trace.jsonl.previous;then tail -n 13000 trace.jsonl.previous;fi;tail -n 13000 trace.jsonl').splitlines()
    x,sr=sf.read(D/'out.wav',dtype='float32',always_2d=True)
    assert len(x)==96*len(x.reshape(-1,96,2)) and sr==16000
    x=x.reshape(-1,96,2)
    rows=source_rows(lines,before['blocks'],after['blocks'],len(x))
    for i,item in enumerate(records):
        seq,ns=warm[item['new_pid']]
        item.update(warmup_blocks=4,first_submission=seq)
        end=warm[records[i+1]['new_pid']][0] if i+1<len(records) else len(x)
        # First selected block must be from this worker's lifetime.
        j=next((k for k in range(seq,end) if rows[k]['ladder']==2 and rows[k]['big_ready_ns']>=ns),None)
        if j is None:continue
        assert j>0 and rows[j-1]['ladder']!=2
        edge=float(abs(x[j,0]-x[j-1,-1]).max())
        ref=float(abs(np.diff(x[j-1:j+1],axis=1)).max())
        item.update(return_seq=j,edge=edge,relative_jump=edge/max(1e-6,ref),
                    warm_to_return_ms=(rows[j]['finish_ns']-ns)/1e6)
    times=[r['host_kill_request_to_ready_ms'] for r in records]
    jumps=[r['relative_jump'] for r in records if 'relative_jump' in r]
    report=dict(service='QPLMS',verified_kills=len(records),selected_again=len(jumps),
        above_double=sum(v>2 for v in jumps),max_relative_jump=max(jumps,default=None),
        median_ms=float(np.median(times)),worst_ms=max(times),blocks=len(rows),
        silent_blocks=after['silent_blocks']-before['silent_blocks'],
        config_sha256=digest,
        pcm_sha256=hashlib.sha256((D/'out.wav').read_bytes()).hexdigest(),trials=records)
    print({k:v for k,v in report.items() if k!='trials'})
    (E/'plms.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
