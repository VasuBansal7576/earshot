#!/usr/bin/env python3
"""Deploy/test only /tmp/models/c_infer in the existing authorized guest."""
import argparse, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
INFRA=HERE.parent.parent/'infra'
opts=['-i',str(INFRA/'state/ssh/guest'),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={INFRA}/state/ssh/known_hosts']
ssh=['ssh',*opts,'-p','2222','root@127.0.0.1']
scp=['scp','-O',*opts,'-P','2222']
REMOTE='/tmp/models/c_infer'
def remote(command,log,timeout=300):
    with (HERE/'logs'/log).open('w') as f:r=subprocess.run([*ssh,command],stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
    print(log,r.returncode);return r.returncode
p=argparse.ArgumentParser();p.add_argument('action',choices=['deploy','validate','bench']);p.add_argument('--model',choices=['big','small','both'],default='both');a=p.parse_args()
if a.action=='deploy':
    if remote(f'uname -a; mkdir -p {REMOTE}/refs-big {REMOTE}/refs-small','qnx-guest-setup.log'):raise SystemExit(1)
    with (HERE/'logs/qnx-deploy.log').open('w') as f:
        r=subprocess.run([*scp,str(HERE/'build/earshot_cli.qnx'),str(HERE/'build/libai_engine.qnx.so'),str(HERE/'big.weights'),str(HERE/'small.weights'),f'root@127.0.0.1:{REMOTE}/'],stdout=f,stderr=subprocess.STDOUT,timeout=120)
        if r.returncode:raise SystemExit(r.returncode)
        for name in ['big','small']:
            ref=HERE.parent/'ref_vectors'/f'{name}-last'
            files=['network_input.f32','neural_output.f32','initial_state.f32','final_state.f32','manifest.json']
            r=subprocess.run([*scp,*[str(ref/x) for x in files],f'root@127.0.0.1:{REMOTE}/refs-{name}/'],stdout=f,stderr=subprocess.STDOUT,timeout=120)
            if r.returncode:raise SystemExit(r.returncode)
    raise SystemExit(remote(f'chmod 755 {REMOTE}/earshot_cli.qnx','qnx-chmod.log'))
results=[]
for name in (['big','small'] if a.model=='both' else [a.model]):
    if a.action=='validate':cmd=f'{REMOTE}/earshot_cli.qnx validate {REMOTE}/{name}.weights {REMOTE}/refs-{name}'
    else:cmd=f'{REMOTE}/earshot_cli.qnx bench {REMOTE}/{name}.weights {REMOTE}/refs-{name}/network_input.f32 10000 200'
    results.append(remote(cmd,f'{name}_qnx_{a.action}.json',600))
raise SystemExit(max(results))
