"""Run matching four-band profiles on the development guest and verify the delivered stream."""
from acceptance import ROOT,stats,SSH
import json,subprocess,sys,hashlib
from pathlib import Path
import soundfile as sf
import numpy as np
D=ROOT/'bridge/out/reference-fit'
def guest(command):return subprocess.check_output(SSH+[command],timeout=15)
def run():
    checks=[]
    guest('echo off > /dev/earshot/tracks;echo cafe > /dev/earshot/preset')
    try:
        for profile in ['ref_mild','ref_moderate','ref_sloping']:
            dest=D/profile
            dest.mkdir(parents=True,exist_ok=True)
            guest(f'echo {profile} > /dev/earshot/fit')
            assert stats()['profile']==profile
            with (dest/'run.log').open('w') as f:
                subprocess.run([sys.executable,ROOT/'bridge/earshot_world.py','--seconds','6','--no-play',
                    '--wav',ROOT/'site/listen/kitchen.wav','--capture',dest],stdout=f,stderr=f,check=True)
            sm=json.loads((dest/'summary.json').read_text())
            y=sf.read(dest/'out.wav')[0]
            assert sm['received']==1000 and not sm['seq_errors'] and np.isfinite(y).all() and np.max(abs(y))<=10**(-6/20)
            checks.append(dict(profile=profile,received=sm['received'],zero=sm['silent_blocks'],peak=float(np.max(abs(y))),
                               sha256=hashlib.sha256((dest/'out.wav').read_bytes()).hexdigest()))
    finally:guest('echo normal > /dev/earshot/fit')
    (ROOT/'docs/evidence/full/reference_guest.json').write_text(json.dumps(checks,indent=2)+'\n')
if __name__=='__main__':run()
