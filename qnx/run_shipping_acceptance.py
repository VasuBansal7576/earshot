#!/usr/bin/env python3
"""Shipping detector integration only: no core held-out/evaluation targets."""
import hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PY=ROOT/'world/.venv/bin/python'
SSH=['ssh','-p','2222','-i',str(ROOT/'infra/state/ssh/guest'),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts','root@127.0.0.1']
SCP=['scp','-O','-P','2222','-i',str(ROOT/'infra/state/ssh/guest'),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts']
def run(cmd,**kw):return subprocess.run([str(x) for x in cmd],check=True,**kw)
evidence=ROOT/'qnx/evidence/shipping';evidence.mkdir(parents=True,exist_ok=True)
paths=list((ROOT/'core').glob('*.[ch]'))+list((ROOT/'qnx/include').glob('*.h'))+list((ROOT/'qnx/src').glob('*.[ch]'))+list((ROOT/'qnx/build/real-real-ort').glob('earshot-*'))+[ROOT/'qnx/build/real-real-ort/core.a',ROOT/'models/qnx_ort/production.tar']
manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
manifest['core_source_status']='Retuned shipping working-tree sources; hashes record build inputs, not a clean Git commit'
(evidence/'build-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
variants=[('shipping-siren-isolated','normal',10,['--chaos','inject_siren']),('shipping-moderate','moderate',60,[]),('shipping-moderate-alarm-free','moderate',60,['--wav',str(ROOT/'bridge/out/shipping-alarm-free-cafe-source/cafe_without_siren.wav')])]
for name,profile,seconds,extra in variants:
    print('START',name,flush=True)
    run(SSH+[f'echo cafe > /dev/earshot/preset; echo {profile} > /dev/earshot/fit'])
    with (ROOT/f'qnx/logs/acceptance-{name}.log').open('w') as log:
        run([PY,ROOT/'qnx/acceptance.py','--name',name,'--seconds',seconds]+extra,stdout=log,stderr=subprocess.STDOUT)
    folder=ROOT/'bridge/out'/name;s=json.loads((folder/'acceptance.json').read_text());time.sleep(.15)
    full=folder/'trace-full.jsonl';run(SCP+['root@127.0.0.1:/data/earshot/trace.jsonl',full],stdout=subprocess.DEVNULL)
    count=0
    with full.open() as source,(folder/'trace.jsonl').open('w') as dst:
        for line in source:
            r=json.loads(line)
            if s['guest_before']['blocks']<r['id']<=s['guest_after']['blocks']:dst.write(line);count+=1
    full.unlink()
    print('CAPTURED',name,'frames',s['output_frames'],'rms_dbfs',round(s['output_rms_dbfs'],3),'exact_silent',s['unexpected_silent_blocks'],'near_silent_total',s['near_silent_blocks'],'near_silent_post_startup',s['post_startup_near_silent_blocks'],'trace_records',count,flush=True)
with (ROOT/'qnx/logs/shipping-chaos.log').open('w') as f:run(SSH+['cat /data/earshot/logs/earshot-chaos.log'],stdout=f)
print('SHIPPING CAPTURES COMPLETE',flush=True)
