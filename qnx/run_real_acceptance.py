#!/usr/bin/env python3
"""Silent, sequential integrated runs with per-run guest trace extraction."""
import hashlib,json,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PY=ROOT/'world/.venv/bin/python'
SSH=['ssh','-p','2222','-i',str(ROOT/'infra/state/ssh/guest'),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts','root@127.0.0.1']
SCP=['scp','-O','-P','2222','-i',str(ROOT/'infra/state/ssh/guest'),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts']
def run(cmd,**kw):return subprocess.run([str(x) for x in cmd],check=True,**kw)
files=sorted(list((ROOT/'qnx/src').glob('*.[ch]'))+list((ROOT/'qnx/include').glob('*.h'))+list((ROOT/'qnx/build/real-real-ort').glob('earshot-*'))+[ROOT/'models/qnx_ort/production.tar',ROOT/'models/agc.h'])
manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}
manifest['pinned_core_archive_sha256']=hashlib.sha256((ROOT/'qnx/build/real-real-ort/core.a').read_bytes()).hexdigest()
manifest['core_source_revision']='a11bda2 (pre-retuning pinned archive)' if manifest['pinned_core_archive_sha256']=='b8191d8e7c2dff2edf6be9ce537ea6026c47f7783f91f8ec19d049aa7e7bf659' else 'not recorded; archive hash is authoritative'
(ROOT/'qnx/logs/integrated-build-sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
tests=[('real-normal','normal',60,[]),('real-moderate','moderate',60,[]),('real-kills','normal',60,['--kills','20']),('real-storm','normal',15,['--chaos','cpu_storm']),('real-loud','normal',15,['--chaos','loud_attack']),('real-siren','normal',15,['--chaos','inject_siren'])]
if len(sys.argv)>1:tests=[t for t in tests if t[0] in sys.argv[1:]]
for name,profile,seconds,extra in tests:
    print('START',name,flush=True)
    run(SSH+[f'echo cafe > /dev/earshot/preset; echo {profile} > /dev/earshot/fit'])
    with (ROOT/f'qnx/logs/acceptance-{name}.log').open('w') as log:
        run([PY,ROOT/'qnx/acceptance.py','--name',name,'--seconds',seconds]+extra,stdout=log,stderr=subprocess.STDOUT)
    folder=ROOT/'bridge/out'/name;s=json.loads((folder/'acceptance.json').read_text())
    # Drain interval exceeds trace worker's 50 ms flush period.
    time.sleep(.15)
    full=folder/'trace-full.jsonl'
    run(SCP+['root@127.0.0.1:/data/earshot/trace.jsonl',full],stdout=subprocess.DEVNULL)
    first=s['guest_before']['blocks'];last=s['guest_after']['blocks'];count=0
    with full.open() as source,(folder/'trace.jsonl').open('w') as dest:
        for line in source:
            t=json.loads(line)
            if first<t['id']<=last:dest.write(line);count+=1
    full.unlink()
    print('PASS',name,'frames',s['output_frames'],'near_silent',s['near_silent_blocks'],'rms_dbfs',round(s['output_rms_dbfs'],3),'trace_records',count,flush=True)
print('ALL INTEGRATED RUNS COMPLETED',flush=True)
