"""Compare the host C forward estimate with the PyTorch development implementation."""
import json
import numpy as np
import torch
import subprocess

from evaluate import spatial
from scenes import OUT,digest
from train import load


def errors(ref,y):
    assert ref.shape==y.shape and np.isfinite(y).all()
    err=ref.astype('d')-y
    return dict(max_abs=float(np.max(abs(err))),
                snr_db=float(10*np.log10(np.sum(ref.astype('d')**2)/(1e-24+np.sum(err**2)))))


def main():
    torch.set_num_threads(1)
    net=load(OUT/'front-v1/best.npz')
    inputs=np.load(OUT/'validation/stereo.npy',mmap_mode='r')
    measured=[]
    expected=[]
    for i in [0,1,2,3,20,21,22,23,60,61,62,63]:
        x=np.ascontiguousarray(inputs[i,:,:2])
        out=subprocess.run([OUT/'front-host','stream'],input=x.tobytes(),capture_output=True,check=True)
        y=np.frombuffer(out.stdout,dtype='<f4')
        ref=np.clip(spatial(net,x),-1,1)
        ref[:64]=0
        measured.append(y)
        expected.append(ref)
        print(i,errors(ref,y),flush=True)
    total=errors(np.concatenate(expected),np.concatenate(measured))
    assert total['max_abs']<1e-4 and total['snr_db']>80
    meta=dict(total,validation=digest(OUT/'validation/manifest.json'),blocks=len(measured)*len(measured[0])//96,
              checkpoint=digest(OUT/'front-v1/best.npz'))
    (OUT/'parity.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(meta)


if __name__=='__main__':
    main()
