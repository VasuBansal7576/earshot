"""Stream both installed speech models on QNX with the deployed thread counts."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess

import numpy as np

from acceptance import ROOT, SSH, stats

E = ROOT / 'docs/evidence/field'
D = ROOT / 'bridge/out/parity-field'
RUNNER = ROOT / 'models/qnx_ort/ort_runner.qnx'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def guest(cmd, **kwargs):
    return subprocess.run(SSH + [cmd], check=True, stdout=subprocess.PIPE,
                          timeout=360, **kwargs).stdout


def compare(a, b):
    x, y = (np.frombuffer(t,dtype='<f4').astype(np.float64) for t in (a,b))
    assert x.shape == y.shape and len(x) and np.isfinite(y).all() and np.isfinite(x).all()
    diff = x - y
    return dict(max_abs=float(abs(diff).max()),
                snr_db=float(10*np.log10(np.sum(x*x)/max(1e-40,np.sum(diff*diff)))))


def run():
    if stats()['streaming']:
        raise RuntimeError('Stop the audio session before testing models.')
    D.mkdir(exist_ok=True,parents=True)
    root = '/tmp/earshot-parity-' + secrets.token_hex(6)
    guest('mkdir '+root)
    reports = []
    try:
        with RUNNER.open('rb') as f:
            guest(f'cd {root} && cat > runner && chmod 755 runner', stdin=f)
        for model,threads,policy in [('small',1,'-C 3 -p 21f'), ('big',2,'-R 6 -p 20f')]:
            ref = ROOT/'models/ref_vectors'/(model+'-last')
            long = ref.with_name(ref.name+'-long')
            source = json.loads((ref/'manifest.json').read_text())
            repeated = json.loads((long/'manifest.json').read_text())
            model_path = f'/data/earshot/models/{model}/{model}-last.onnx'
            digest = sha(guest('cat '+model_path))
            assert digest == source['onnx_sha256'] and repeated['blocks'] == 10000
            signal = (ref/'network_input.f32').read_bytes()
            assert len(signal) == 2000*192*4 and sha(signal) == source['files']['network_input']['sha256']
            guest(f'cd {root} && cat > network_input.f32',input=signal)
            cmd = (f'cd {root} && LD_LIBRARY_PATH=/data/earshot/lib on {policy} ./runner '
                   f'stream {model_path} {model} . {threads} out.f32 10000')
            with (D/(model+'.log')).open('wb') as log:
                row = json.loads(guest(cmd,stderr=log).splitlines()[-1])
            assert row['threads'] == threads and row['blocks'] == 10000 and row['reset_count'] == 1
            for suffix,filename in [('', 'neural_output.f32'), ('.state','final_state.f32')]:
                reference = (long/filename).read_bytes()
                assert sha(reference) == repeated['files'][filename]['sha256']
                received = guest(f'cat {root}/out.f32{suffix}')
                (D/(model+'.f32'+suffix)).write_bytes(received)
                score = compare(reference,received)
                if suffix:
                    row['final_state_max_abs'] = score['max_abs']
                    row['state_within_1e_4'] = score['max_abs'] <= 1e-4
                else:
                    assert len(received) == 10000*96*4
                    row.update(score, input_sha256=sha(signal), model_sha256=digest,
                               runner_sha256=sha(RUNNER.read_bytes()), qnx_sha256=sha(received),
                               pytorch_sha256=sha(reference))
            reports.append(row)
            print(model, row['max_abs'], row['snr_db'], 'state', row['final_state_max_abs'], flush=True)
    finally:
        guest(f'cd {root} && rm -f runner out.f32 out.f32.state network_input.f32 && cd / && rmdir {root}')
    (E/'parity.json').write_text(json.dumps(reports, indent=2)+'\n')


if __name__ == '__main__':
    run()
