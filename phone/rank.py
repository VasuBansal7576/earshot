"""Train an offline, causal shortcut ranker from the original 200 QNX meter scenes.

The app reads only the compact constants in phone/index.html. The reference
implementation needs NumPy. Fitting the model additionally needs scikit-learn.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'docs/evidence/field'
PAGE=ROOT/'phone/index.html'
BANKS=[[2,3,13,16,17],[0,1,4,8,9],[5,6,10,11,12],[7,14,15,18,19]]
MODEL=re.compile(r'const shortcutModel=(\{[^\n]+\});')
STEPS=5


def features(values):
    x=np.maximum(-100,np.asarray(values,dtype=float))
    assert x.shape==(20,) and np.isfinite(x).all()
    other=(x.sum()-x)/19
    runner=np.sort(x)[-2]
    clip=lambda d:np.clip(d,-45,45)/12
    second=np.where(x==x.max(),runner,x.max())
    distance=x-x.max()
    mean=np.zeros(20)
    next_best=np.zeros(20)
    for bank in BANKS:
        a=x[bank]
        mean[bank]=(a.sum()-a)/4
        next_best[bank]=np.where(a==a.max(),np.sort(a)[-2],a.max())
    level=(x+50)/12
    contrast=clip(x-mean)
    above=clip(x-next_best)
    identity=np.eye(20)
    return np.column_stack([level,clip(x-second),clip(x-other),contrast,above,
            np.maximum(0,distance/12+1),clip(x-np.median(x)),identity,identity*level,
            identity*contrast,identity*above,np.tile(np.clip(level,-4,2),(20,1))])


def series(scene):
    recent=[]
    for frame in scene['observations']:
        if not frame or not frame['full']:
            recent.clear()
            yield None
            continue
        recent.append(features(frame['db']))
        recent=recent[-STEPS:]
        yield np.column_stack([recent[-1],np.max(recent,axis=0),np.mean(recent,axis=0)])


def read():
    match=MODEL.findall(PAGE.read_text())
    assert len(match)==1
    return json.loads(match[0])


def source(path):
    return hashlib.sha256((E/path).read_bytes()).hexdigest()


def train():
    from sklearn.linear_model import LogisticRegression
    items=json.loads((E/'meter_inputs.json').read_text())['scenes']
    frames=[json.loads(s) for s in (E/'meter_frames.jsonl').read_text().splitlines()]
    x=[]
    y=[]
    assert len(items)==len(frames)==200
    for i,(scene,row) in enumerate(zip(items,frames,strict=True)):
        assert scene['seed']==481250+i==row['seed'] and row['input_sha256']==scene['sha256']
        for f in series(row):
            if f is not None:
                x.append(f)
                y.extend(k in scene['classes'] for k in range(20))
    mat=np.concatenate(x)
    assert mat.shape==(len(y),321)
    fit=LogisticRegression(C=.12,max_iter=500).fit(mat,y)
    assert fit.n_iter_[0]<500
    return dict(steps=STEPS,banks=BANKS,threshold=-.4,floor=-63,
                development=source('meter_frames.jsonl'),recipes=source('meter_inputs.json'),
                bias=round(float(fit.intercept_[0]),7),w=np.round(fit.coef_[0],7).tolist())


def rank(model,scene):
    assert (model['steps']==STEPS and model['banks']==BANKS and len(model['w'])==321
            and model['floor']==-63 and model['threshold']==-.4)
    for x,frame in zip(series(scene),scene['observations'],strict=True):
        if x is None:
            yield []
            continue
        z=x@model['w']+model['bias']
        choices=[k for k in range(20) if z[k]>=model['threshold'] and frame['db'][k]>model['floor']]
        yield sorted(choices,key=lambda k:-z[k])[:3]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    args=p.parse_args()
    if not __debug__:
        p.error('Use Python with assertions enabled')
    frozen=train()
    if args.write:
        result,n=MODEL.subn('const shortcutModel='+json.dumps(frozen,separators=(',',':'),allow_nan=False)+';',PAGE.read_text())
        assert n==1
        PAGE.write_text(result)
    assert read()==frozen
    print('PASS 322 coefficients from 200 original scenes. No audio, identity or history is stored by the model.')
