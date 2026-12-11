#!/usr/bin/env python3
"""Check exact parent API: interleaved post-AGC input, mono delayed output."""
import ctypes as ct, json, tempfile
from pathlib import Path
import numpy as np
from validate import HERE,P,ptr,engine
lib=ct.CDLL(str(HERE/'build/libai_engine.dylib'))
lib.ai_init.argtypes=[ct.c_char_p];lib.ai_step.argtypes=[P,P]
out=np.empty(96,dtype='f4')
z=np.zeros(192,dtype='f4');assert lib.ai_step(ptr(z),ptr(out))!=0 and not np.any(out)
assert lib.ai_init(str(HERE).encode())==0
step,s,hold=engine('big')
x=np.fromfile(HERE.parent/'ref_vectors/big-last/network_input.f32',dtype='<f4').reshape(-1,2,96)
mx=0.
for planar in x[:100]:
    inter=planar.T.copy().ravel()
    assert lib.ai_step(ptr(inter),ptr(out))==0
    ref=step(planar.ravel());mx=max(mx,float(np.max(np.abs(out-ref))))
assert mx==0
lib.ai_reset();step,s,hold=engine('big')
inter=x[0].T.copy().ravel();assert lib.ai_step(ptr(inter),ptr(out))==0
assert np.array_equal(out,step(x[0].ravel()))
inter[0]=float('nan');assert lib.ai_step(ptr(inter),ptr(out))!=0 and not np.any(out)
# Failed reinitialization retains the previous valid instance; reset remains usable.
assert lib.ai_init(b'/path/that/does/not/exist')!=0
lib.ai_reset();inter=x[0].T.copy().ravel();assert lib.ai_step(ptr(inter),ptr(out))==0
with tempfile.TemporaryDirectory(prefix='adapter-',dir=HERE/'build') as d:
    folder=Path(d)
    for name in ['big','small']:(folder/f'{name}.weights').symlink_to(HERE/f'{name}.weights')
    for name in ['big','small']:
        (folder/'ai_engine.conf').write_text(f'# shared parent config\nmodel = {name}\nthreads=2\n')
        assert lib.ai_init(str(folder).encode())==0
        step,s,hold=engine(name)
        for planar in x[:10]:
            inter=planar.T.copy().ravel();assert lib.ai_step(ptr(inter),ptr(out))==0
            assert np.array_equal(out,step(planar.ravel()))
    (folder/'ai_engine.conf').write_text('model=invalid\n');assert lib.ai_init(str(folder).encode())!=0
report=dict(blocks=100,interleaved_adapter_vs_planar_core_maxabs=mx,reset_verified=True,uninitialized_rejected=True,nonfinite_input_rejected=True,failed_reinit_preserves_instance=True,config_selects_big_and_small=True,invalid_model_rejected=True,threads_setting_ignored_single_thread=True)
print(json.dumps(report,indent=2));(HERE/'logs/adapter_checks.json').write_text(json.dumps(report,indent=2)+'\n')
