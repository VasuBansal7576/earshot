#!/usr/bin/env python3
"""Run isolated ORT guest measurements; never starts or restarts the shared VM."""
import argparse,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
SSH=['ssh','-p','2222','-i','/Users/vasu/Desktop/Earshot/infra/state/ssh/guest','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=/Users/vasu/Desktop/Earshot/infra/state/ssh/known_hosts','root@127.0.0.1']
SCP=['scp','-O','-P','2222','-i','/Users/vasu/Desktop/Earshot/infra/state/ssh/guest','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=/Users/vasu/Desktop/Earshot/infra/state/ssh/known_hosts']
p=argparse.ArgumentParser();p.add_argument('--phase',choices=['bench','stream','adapter'],required=True);a=p.parse_args()
logs=ROOT/'qnx_ort/logs';logs.mkdir(exist_ok=True)
if a.phase=='bench':
 rows=[]
 for model in ['big','small']:
  for threads in [1,2]:
   path=logs/f'guest-{model}-{threads}t-bench.log'
   cmd=f'cd /tmp/models/ort && LD_LIBRARY_PATH=/tmp/models/ort/lib ./ort_runner bench {model}-last.onnx {model} refs/{model}-last {threads} 10000'
   with path.open('w') as f:r=subprocess.run(SSH+[cmd],stdout=f,stderr=subprocess.STDOUT)
   if r.returncode:raise RuntimeError((path,r.returncode))
   row=json.loads(next(x for x in reversed(path.read_text().splitlines()) if x.startswith('{')));rows.append(row);print(json.dumps(row),flush=True)
   (logs/'guest-bench.json').write_text(json.dumps(rows,indent=2)+'\n')
elif a.phase=='adapter':
 for model in ['big','small']:
  cmd=f'cd /tmp/models/ort && LD_LIBRARY_PATH=/tmp/models/ort/lib ./adapter_test.qnx production/models/{model} refs/{model}-last'
  path=logs/f'adapter-{model}.log'
  with path.open('w') as f:r=subprocess.run(SSH+[cmd],stdout=f,stderr=subprocess.STDOUT)
  if r.returncode:raise RuntimeError((path,r.returncode))
  row=json.loads(next(x for x in reversed(path.read_text().splitlines()) if x.startswith('{')));assert row['pass'];print(model,row,flush=True)
else:
 rows=json.loads((logs/'guest-bench.json').read_text())
 for model in ['big','small']:
  threads=min((x for x in rows if x['model']==model),key=lambda x:x['p99_ms'])['threads']
  cmd=f'cd /tmp/models/ort && LD_LIBRARY_PATH=/tmp/models/ort/lib ./ort_runner stream {model}-last.onnx {model} refs/{model}-last {threads} {model}-long.f32 10000'
  path=logs/f'guest-{model}-long.log'
  with path.open('w') as f:r=subprocess.run(SSH+[cmd],stdout=f,stderr=subprocess.STDOUT)
  if r.returncode:raise RuntimeError((path,r.returncode))
  dest=ROOT/'ref_vectors'/f'{model}-last-long'
  for suffix in ['', '.state']:
   subprocess.run(SCP+[f'root@127.0.0.1:/tmp/models/ort/{model}-long.f32{suffix}',str(dest/f'qnx-ort-output.f32{suffix}')],check=True)
  print(model,'stream complete',threads,'threads',flush=True)
