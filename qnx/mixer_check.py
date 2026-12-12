"""Exercise gain moves on a known recording through the QNX wire and verify the safety stamps."""
import json,subprocess,sys,hashlib,re
from pathlib import Path
from source_trace import source_rows
from acceptance import ROOT,SSH,stats
import soundfile as sf
import numpy as np
import time
D=ROOT/'bridge/out/mixer-field';E=ROOT/'docs/evidence/field'
def remote(cmd):
    return subprocess.check_output(SSH+[cmd],text=True,timeout=12)
def run():
    log=remote('cat /data/earshot/logs/earshot-supervisor.log')
    assert '20-channel model available=1' in log and 'enforced' in log
    denials={}
    for item in ['denial output shm','denial safety control','denial raise20to63','socket probe','denial control mprotect']:
        hit=re.search(re.escape(item)+r'.*?=-1 errno=(\d+)',log)
        if not hit:raise RuntimeError(item+' was not denied')
        denials[item]=int(hit[1])
    for kind in ('mix','horn'):
        item='control probe /dev/earshot/'+kind
        hit=re.search(item+r' fd=-1 errno=(\d+)',log)
        if not hit:raise RuntimeError(item+' was not denied')
        denials[item]=int(hit[1])
    roles={}
    for role,file in [('big','earshot-supervisor'),('small','earshot-supervisor-small')]:
        text=remote('cat /data/earshot/logs/'+file+'.log')
        probes=[dict(pair.split('=',1) for pair in line.split()[1:]) for line in text.splitlines() if line.startswith('probe_summary ')]
        assert probes and all(p['role']==role and p['secured']=='1' and p['uid']==p['gid']=='65534' and
            p['network']==p['priority']==p['setuid']=='1' and p['controls']=='2' and
            all(p[k] in ('1','13') for k in ('mprotect','safety','output')) for p in probes)
        roles[role]=dict(probes=probes,log_sha256=hashlib.sha256(text.encode()).hexdigest(),
                         last_probe=[line for line in text.splitlines() if line.startswith(('denial ','secpol transition','socket probe','control probe '))][-10:])
    (E/'worker_checks.json').write_text(json.dumps(roles,indent=2)+'\n')
    (E/'denials.json').write_text(json.dumps(denials,indent=2)+'\n')
    rows=[];safety=[]
    remote('echo normal >/dev/earshot/fit; echo on >/dev/earshot/tracks')
    try:
        for name,updates in [('default',[]),('birds',[(2,10)]),('nature',[(2,4),(7,4),(14,4),(18,4)]),('all',[(i,-5) for i in range(20) if i!=17])]:
            remote('echo cafe > /dev/earshot/preset; '+'; '.join(f'echo "{i} {v}" > /dev/earshot/tracks' for i,v in updates))
            before=stats()['blocks']
            dest=D/name;dest.mkdir(parents=True,exist_ok=True)
            cmd=[sys.executable,ROOT/'bridge/earshot_world.py','--seconds','6','--no-play','--wav',ROOT/'world/out/eval/scene_0003_park/mix_binaural.wav','--capture',dest]
            with (dest/'run.log').open('w') as f:
                proc=subprocess.Popen(cmd,stdout=f,stderr=f)
                data=[]
                while proc.poll() is None:
                    time.sleep(.15);data.append(stats())
                if proc.returncode:raise RuntimeError(dest)
            time.sleep(.2)
            lines=remote('cd /data/earshot; if test -s trace.jsonl.previous; then tail -n 1400 trace.jsonl.previous; fi; tail -n 1400 trace.jsonl').splitlines()
            tr=source_rows(lines,before,stats()['blocks'],1000)
            assert all(t['small_status']==1 for t in tr if t['ai_candidate']==2)
            safety.extend([(t['safety_ready_ns']-t['arrival_ns'])/1e6 for t in tr if t['safety_ready_ns']])
            y=sf.read(dest/'out.wav')[0]
            sm=json.loads((dest/'summary.json').read_text())
            active=[r for r in data if r['tracks_active']]
            peak_meters=np.max([r['levels'] for r in data],axis=0)
            r=dict(mode=name,returned=sm['received'],zero=sm['silent_blocks'],sequence_errors=sm['seq_errors'],
                   big=sum(t['ai_candidate']==2 for t in tr),small=sum(t['ai_candidate']==1 for t in tr),
                   raw=sum(t['ai_candidate']==0 for t in tr),safety_stamped=sum(bool(t['safety_ready_ns']) for t in tr),
                   measured_channels=sum(float(v)>-120 for v in peak_meters),
                   complete_meter_polls=sum(r['meter_mask']==(1<<20)-1 for r in data),
                   active_polls=len(active),polls=len(data),peak=float(abs(y).max()),rms=float(np.std(y)),
                   meters_dbfs=peak_meters.tolist(),sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest())
            print(name,r['big'],r['small'],r['raw'],r['active_polls'],r['rms'],flush=True)
            rows.append(r)
    finally:remote('echo off >/dev/earshot/tracks; echo cafe >/dev/earshot/preset')
    (E/'mixer.json').write_text(json.dumps(rows,indent=2)+'\n')
    report={'n':len(safety),'arrival_to_safety_ms':np.percentile(safety,[50,99,100]).tolist()}
    (E/'safety_lane.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':run()
