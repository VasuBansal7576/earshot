"""HASPI v2 on every prespecified QNX return. Run with hearing/.venv/bin/python."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
import os
from pathlib import Path
import sys

for key in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ.setdefault(key,'1')

import numpy as np
import soundfile as sf
from listen import c,h,E,ROOT,INDICES,FORWARD,SPEECH,jobs,folder,inputs

sys.path.insert(0,str(ROOT/'hearing'))
import score_qnx as q


@lru_cache(maxsize=1)
def data():
    signals=np.load(c.SOURCE/'stereo.npy',mmap_mode='r')
    return signals,c.read(c.SOURCE/'manifest.json')


def measure(case):
    scene,profile,conditions=case
    x,dry,voice=inputs(scene,*data())
    n=len(x)-h.LATENCY
    seed=q.cec2_seed(scene)
    rows=[]
    for mode in conditions:
        skip=h.LATENCY if mode!= 'unaided' else 0
        if skip:
            path=folder(scene,profile,mode)
            y,sr=sf.read(path/'out.wav',dtype='float32')
            rec=c.read(path/'meta.json')
            assert sr==16000 and y.shape==x.shape and rec['output_sha256']==h.sha(y)
            assert rec['input_sha256']==h.sha(x) and rec['reference_sha256']==h.sha(dry)
            assert rec['trace_sha256']==c.digest_file(path/'trace.jsonl')
            assert rec['estimate_sha256']==(h.sha(voice) if mode==FORWARD else None)
        else:
            y=x
        y=y[skip:skip+n]
        score=q.score.haspi_cec2(dry[:n].astype('d'),16000,y.astype('d'),16000,profile,'be',seed)
        value=score['haspi_be']
        assert 0<=value<=1
        rows.append(dict(scene=scene,profile=profile,condition=mode,seed=seed,
            skip=skip,frames=n,pcm_sha256=h.sha(y),reference_sha256=h.sha(dry[:n]),haspi=value))
    return rows


def summarize(pairs):
    names=('unaided',SPEECH,FORWARD)
    values=np.asarray([[row[k] for k in names] for row in pairs])
    comparisons={}
    for i,name in enumerate(names[:-1]):
        d=values[:,2]-values[:,i]
        comparisons[name]=dict(change=float(d.mean()),median=float(np.median(d)),best=float(d.max()),
            worst=float(d.min()),higher=int(np.sum(d>0)),lower=int(np.sum(d<0)),
            interval=list(q.bootstrap_ci(d)))
    return dict(n=len(pairs),mean=dict(zip(names,values.mean(axis=0).tolist())),forward_minus=comparisons)


def run(workers):
    records=c.read(E/'direction_captures.json')['records']
    assert len(records)==54 and records==[c.read(folder(*job)/'meta.json') for job in jobs()]
    assert all(rec['build_sha256']==c.digest_file(E/'build.json') and
        rec['direction_sha256']==c.digest_file(E/'direction.json') and rec['delay']==174 for rec in records)
    c.load()
    tasks=[(str(771043+i),'moderate',['unaided',SPEECH,FORWARD]) for i in INDICES]
    tasks.extend((scene,profile,[FORWARD]) for scene in h.DEMOS for profile in h.PROFILES)
    rows=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,batch in enumerate(pool.map(measure,tasks)):
            print(i+1,'/',len(tasks),batch[0]['scene'],batch[0]['profile'],[round(r['haspi'],4) for r in batch],flush=True)
            rows.extend(batch)
    assert len(rows)==72
    path=E/'direction_scores.csv'
    with path.open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    report_comparisons(path,tasks,rows)


def report_comparisons(path,tasks,rows):
    assert len(rows)==72 and len(tasks)==36
    assert [(r['scene'],r['profile'],r['condition']) for r in rows]==[
        (scene,profile,key) for scene,profile,keys in tasks for key in keys]
    with (E/'profiles.csv').open() as f:
        original={(r['scene'],r['profile']):r for r in csv.DictReader(f)}
    calibration=c.read(E/'hearing.json')
    assert calibration['profiles_sha256']==c.digest_file(E/'profiles.csv')
    pairs=[]
    for scene,profile,_ in tasks:
        item=dict(scene=scene,profile=profile,group='demo' if scene in h.DEMOS else c.TYPES[(int(scene)-771043)%6])
        if scene in h.DEMOS:
            base=original[scene,profile]
            item.update(unaided=float(base['unaided']),speech=float(base['earshot']))
        for r in rows:
            if (r['scene'],r['profile'])==(scene,profile):
                item[r['condition']]=r['haspi']
        pairs.append(item)
    stats=dict(challenge=summarize(pairs[:18]),
        groups={k:summarize([p for p in pairs if p['group']==k]) for k in c.TYPES[:3]},
        demo={k:summarize([p for p in pairs[18:] if p['profile']==k]) for k in h.PROFILES})
    report=dict(scores_sha256=c.digest_file(path),capture_sha256=c.digest_file(E/'direction_captures.json'),
        demo_sha256=calibration['profiles_sha256'],reference_file_sha256=c.digest_file(ROOT/'direction/reference.py'),
        measure='HASPI v2 better ear. Original target at 65 dB SPL under the CEC2 convention. Same trim and seed in each triplet.',
        challenge_design='Moderate simulated loss. Both QNX conditions use speech 0 dB and background −14 dB. Six rooms per group.',
        demo_design='Exploratory. Original preset scores are unchanged. Forward uses 0 and −14 dB in every scene, so the mix also changes.',
        uncertainty='Paired 95% percentile bootstrap over these simulated scenes. Source utterances can repeat. No listener study.',
        resamples=q.BOOT_N,bootstrap_seed=q.BOOT_SEED,pairs=pairs,**stats)
    h.save(E/'direction_hearing.json',report)
    print(json.dumps(stats,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,choices=range(1,5),default=2)
    if not __debug__:
        p.error('Measurements require assertions enabled')
    run(p.parse_args().workers)
