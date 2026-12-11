"""100k single-worker inferences per model on the development guest. No audio stream."""
from acceptance import ROOT,SSH,stats
import json,subprocess
from pathlib import Path
D=ROOT/'bridge/out/bench100k'
E=ROOT/'docs/evidence/full'
D.mkdir(parents=True,exist_ok=True)
def remote(cmd,**kw):
    return subprocess.run(SSH+[cmd],check=True,**kw)
base='/tmp/earshot-step-benchmark'
remote(f'mkdir -p {base}/big {base}/small')
with (ROOT/'models/qnx_ort/ort_runner.qnx').open('rb') as f:remote(f'cat > {base}/runner && chmod 755 {base}/runner',stdin=f)
reports={}
for name in ['small','big']:
    raw=ROOT/f'models/ref_vectors/{name}-last/network_input.f32'
    with raw.open('rb') as f:remote(f'cat > {base}/{name}/network_input.f32',stdin=f)
    cmd=f'cd {base} && LD_LIBRARY_PATH=/data/earshot/lib ./runner bench /data/earshot/models/{name}/{name}-last.onnx {name} {name} 1 100000'
    with (D/f'{name}.log').open('w') as log:
        result=remote(cmd,stderr=log,stdout=subprocess.PIPE,timeout=1500)
    reports[name]=json.loads(result.stdout.splitlines()[-1])
    assert reports[name]['blocks']==100000
    (E/'benchmark.json').write_text(json.dumps(reports,indent=2)+'\n')
    print(reports[name],flush=True)
