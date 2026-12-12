"""Score the prototype against held voices with level-sensitive and invariant metrics."""
import argparse
from collections import defaultdict
import json
import numpy as np
import torch
from filter import transform, features, synthesis, combine, DELAY
from scipy.signal import lfilter
from scenes import OUT, digest
from train import load

def snr(ref,y):
    x=ref.astype('d')-np.mean(ref)
    y=y.astype('d')-np.mean(y)
    norm=lambda a: np.sum(a*a)+1e-18
    p=x*np.sum(x*y)/norm(x)
    return 10*np.log10([norm(x)/norm(x-y),norm(p)/norm(p-y),norm(y)/norm(x)])


def blend(m,s,raw,low=.025,high=.15):
    # A strong, already centered talker or duplicated mono channel doesn't
    # need enhancement. Estimate benefit without a clean reference and
    # interpolate back to the original center when very little is removed.
    def power(x):
        return lfilter([.05],[1,-.95],np.sum(np.abs(x)**2,axis=2),axis=1)
    p=power(m)
    change=power(raw-m)/(p+1e-9)
    side=power(s)/(p+1e-9)
    mix=np.clip((change-low)/(high-low),0,1)*np.clip(side*400,0,1)
    mix=(mix**2*(3-2*mix)).astype('f')
    return m+mix[...,None]*(raw-m)


def spatial(net,pair):
    x,m,s=features(transform(pair[None]))
    with torch.inference_mode():
        a=net(torch.from_numpy(x[0])).numpy()
    raw=combine(a[None],m,s)
    return synthesis(blend(m,s,raw))[0]


def benchmark(path,split):
    source=OUT/split
    scenes=json.loads((source/'manifest.json').read_text())
    assert scenes['sha256']==digest(source/'stereo.npy')
    signals=np.load(source/'stereo.npy',mmap_mode='r')
    results=defaultdict(list)
    model=load(path)
    for r,x in zip(scenes['rows'],signals):
        target=x[:-DELAY,2]
        mono=x[:-DELAY,:2].mean(axis=1)
        f,m,s=features(transform(x[None,:,:2]))
        with torch.inference_mode():
            controls=model(torch.from_numpy(f[0])).numpy()
        estimate=combine(controls[None],m,s)
        for tag,raw in [('no blend',estimate),('soft',blend(m,s,estimate)),
                        ('light',blend(m,s,estimate,.055,.21))]:
            y=synthesis(raw)[0,DELAY:]
            before=snr(target,mono)
            out=snr(target,y)
            results[(r['kind'],tag)].append((before[0],out[0],out[0]-before[0],out[1]-before[1],out[2]))
    for kind,rows in results.items():
        a=np.array(rows)
        print(kind,len(a),'input, output, delta, SI delta, level',a.mean(axis=0).round(2),'improved',sum(a[:,2]>0))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name',default='front-v1')
    args=p.parse_args()
    torch.set_num_threads(1)
    benchmark(OUT/args.name/'best.npz','validation')
