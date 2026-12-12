"""Run a restricted, transient AArch64 spatial filter on the private development VM.

Only the operator calls this helper. No browser supplies a path, command or
host. The ephemeral directory contains the program, never audio or settings.
"""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import secrets
import subprocess

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'qnx/build/direction/earshot-front'
SSH=['ssh','-T','-p','2222','-i',str(ROOT/'infra/state/ssh/guest'),
     '-o','ConnectTimeout=4','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
     '-o',f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts','root@127.0.0.1']
HEADER=b'QNX earshot_ai_t uid=65534 gid=65534'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def remote(cmd,timeout=12,**extra):
    return subprocess.run(SSH+[cmd],capture_output=True,timeout=timeout,check=True,**extra)


@contextmanager
def helper():
    binary=BIN.read_bytes()
    stamp=BIN.with_suffix('.json')
    identity=json.loads(stamp.read_text())
    if (binary[:6]!=b'\x7fELF\x02\x01' or binary[18:20]!=b'\xb7\x00' or
            identity['binary']!=digest(binary) or identity['source']!=sources()):
        raise RuntimeError('Rebuild the spatial helper before use')
    place='/tmp/earshot-front-'+secrets.token_hex(12)
    program=place+'/front'
    remote('test "$(uname -sm)" = "QNX QEMU_virt" && test -r /dev/earshot/stats && '
           'test -f /data/earshot/workers.plms && umask 077 && mkdir '+place)
    try:
        remote(f'cat >{program} && chmod 700 {program}',input=binary)
        if remote('cat '+program).stdout!=binary:
            raise RuntimeError('Guest program differs from verified host binary')
        yield program
    finally:
        remote(f'rm -f {program} && rmdir {place}')


def sources():
    return {name:digest((ROOT/'direction'/name).read_bytes()) for name in
            ('front.h','front.c','runner.c','parameters.inc','build.sh')}


def infer(program,stereo,measure=False):
    a=np.asarray(stereo,dtype='<f4',order='C')
    if (a.ndim!=2 or a.shape[1]!=2 or len(a)%96 or not 96<=len(a)<=16000*120 or
            not np.isfinite(a).all() or abs(a).max()>1):
        raise ValueError('Expected bounded stereo 16 kHz samples in complete periods')
    result=remote(program+(' measure' if measure else ' stream'),timeout=45,input=a.tobytes())
    n=len(a)//96
    lines=result.stderr.splitlines()
    if HEADER not in lines or not lines[-1:]==[f'completed={n}'.encode()]:
        raise ValueError('Missing guest confinement or completion report')
    dtype=[('estimate','<f4',96)]+([('elapsed','<u8')] if measure else [])
    records=np.frombuffer(result.stdout,dtype=dtype)
    y=records['estimate'].copy().reshape(-1)
    if len(records)!=n or not np.isfinite(y).all() or abs(y).max()>1 or np.any(y[:64]):
        raise ValueError('Bad spatial estimate')
    if measure:
        return y,records['elapsed'].copy()
    return y


def seal():
    raw=BIN.read_bytes()
    BIN.with_suffix('.json').write_text(json.dumps(dict(binary=digest(raw),source=sources()),indent=2)+'\n')


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--seal']:
        seal()
    elif len(sys.argv)==1:
        rng=np.random.default_rng(17)
        x=rng.normal(0,.02,(96*300,2)).astype('<f4')
        with helper() as program:
            y,t=infer(program,x,True)
        ref=subprocess.check_output([ROOT/'direction/out/front-host','stream'],input=x.tobytes())
        difference=max(abs(y-np.frombuffer(ref,'<f4')))
        assert difference<1e-4
        print('300 QNX blocks. Worst error',difference,'median µs',np.median(t)/1000,'p99',np.percentile(t,99)/1000)
    else:
        raise SystemExit('Unknown argument')
