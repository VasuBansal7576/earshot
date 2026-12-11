#!/usr/bin/env python3
"""Small ownership/state-resume checks, independent of the parity driver."""
import ctypes as ct, json
from pathlib import Path
import numpy as np
from validate import engine,ptr,P,HERE

results={}
for name in ['big','small']:
    step,s,hold=engine(name);lib,blob,model,work=hold
    rng=np.random.default_rng(123);x=(rng.standard_normal((192,))*.005).astype('f4')
    initial=s.copy();y=step(x);next_s=s.copy()
    separate=np.empty_like(s);out=np.empty(96,dtype='f4')
    rc=lib.ear_step(model,ptr(x),ptr(initial),ptr(out),ptr(separate),work)
    assert rc==0 and np.array_equal(y,out) and np.array_equal(next_s,separate)
    assert np.count_nonzero(initial)==0
    # Copying state into a new instance resumes the stream exactly.
    step2,s2,hold2=engine(name);s2[:]=next_s
    assert np.array_equal(step(x),step2(x)) and np.array_equal(s,s2)
    lib.ear_reset.argtypes=[ct.c_void_p,P];lib.ear_reset(model,ptr(s));assert not np.any(s)
    assert np.array_equal(step(x),y) and np.array_equal(s,next_s)
    # Input/blob malformed size checks, not a cryptographic integrity test.
    temp=ct.create_string_buffer(lib.ear_model_bytes());assert lib.ear_init(temp,len(temp),blob,63)<0
    broken=ct.create_string_buffer(blob.raw[:-1]);broken[0]=b'X';assert lib.ear_init(temp,len(temp),broken,len(broken)-1)<0
    results[name]=dict(separate_state_equals_inplace=True,state_resume_exact=True,reset_reproducible=True,truncated_header_rejected=True,bad_magic_rejected=True)
print(json.dumps(results,indent=2));(HERE/'logs/api_checks.json').write_text(json.dumps(results,indent=2)+'\n')
