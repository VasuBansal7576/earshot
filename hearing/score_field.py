"""Paired HASPI v2 comparisons on the current guest, one common interval per scene.

All source files, fits and delays come from qnx/hearing_trial.py. Scoring uses
the dry speaker reference and the unmodified QNX samples. No MSBG or loudness
matching occurs here. The no-loss condition is scored with a flat audiogram.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import os
from pathlib import Path
import sys

for name in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ.setdefault(name,'1')

import numpy as np
import score_qnx as q

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'qnx'))
import hearing_trial as h

E=h.E
SHORTS=('normal','unaided','fitted_raw','earshot')
LONGS=('normal','unaided','earshot')


def measure(job):
    scene,profile,conditions=job
    path,source=h.paths(scene,profile,True)
    dry=q.common.read_audio(source.parent/'stems/target_speech_dry.wav')[0]
    mix=q.common.read_audio(source)[0]
    delay=h.read(path/'meta.json')['latency_samples']
    size=len(mix)-delay
    assert len(dry)==len(mix) and delay==h.LATENCY
    seed=q.cec2_seed(scene)
    result=[]
    for condition in conditions:
        if condition in ('normal','unaided'):
            y=mix[:size]
        else:
            cap=h.paths(scene,profile,condition=='earshot')[0]
            y=q.common.read_audio(cap/'out.wav')[0][delay:]
        assert y.shape==dry[:size].shape and np.isfinite(y).all()
        listener='normal_hearing' if condition=='normal' else profile
        score=q.score.haspi_cec2(dry[:size],q.SR,y,q.SR,listener,'be',seed)
        value=score['haspi_be']
        assert 0<=value<=1
        result.append(dict(scene_id=scene,set='demo' if scene in h.DEMOS else 'eval',
                           condition=condition,profile=listener,haspi=value,
                           n_samples=size,seed=seed,delay_used_samples=0 if condition in ('normal','unaided') else delay,
                           pcm_sha256=h.sha(y.astype('<f4').tobytes())))
    return result


def write(name,rows):
    with (E/name).open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def summary(rows,conditions):
    by_scene={}
    for row in rows:
        by_scene.setdefault(row['scene_id'],{})[row['condition']]=row['haspi']
    assert all(set(values)==set(conditions) for values in by_scene.values())
    samples={condition:np.array([v[condition] for v in by_scene.values()]) for condition in conditions}
    comparisons={}
    for condition in conditions:
        if condition in ('normal','earshot'):
            continue
        delta=samples['earshot']-samples[condition]
        comparisons[condition]=dict(improved=int(np.sum(delta>0)),worse=int(np.sum(delta<0)),
            mean=float(delta.mean()),median=float(np.median(delta)),ci95=list(q.bootstrap_ci(delta)),
            min=float(delta.min()),max=float(delta.max()))
    return dict(n=len(by_scene),means={k:float(v.mean()) for k,v in samples.items()},earshot_minus=comparisons)


def run(workers):
    capture=E/'profile_captures.json'
    records=h.read(capture)['records']
    assert len(records)==81 and [h.validate(*job) for job in h.jobs()]==records
    jobs=[(s,'moderate',SHORTS) for s in h.short_set()]
    for scene in sorted(h.DEMOS):
        for i,profile in enumerate(h.PROFILES):
            jobs.append((scene,profile,LONGS if not i else LONGS[1:]))
    rows=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,group in enumerate(pool.map(measure,jobs)):
            rows.extend(group)
            print(i+1,'/',len(jobs),group[0]['scene_id'],group[-1]['profile'],
                  [round(r['haspi'],4) for r in group],flush=True)
    assert len(rows)==162
    write('scores.csv',rows)
    evals=[r for r in rows if r['set']=='eval']
    demos=[r for r in rows if r['set']=='demo']
    normal=[r for r in demos if r['condition']=='normal']
    pairs=[]
    by_profile={}
    for profile in h.PROFILES:
        group=[r for r in demos if r['profile']==profile]
        by_profile[profile]=summary(group+normal,LONGS)
        for scene in sorted(h.DEMOS):
            fixed={r['condition']:r['haspi'] for r in group if r['scene_id']==scene}
            pairs.append(dict(scene=scene,profile=profile,**fixed,delta=fixed['earshot']-fixed['unaided']))
    write('profiles.csv',pairs)
    report=dict(algorithm='HASPI v2, CEC2 convention, better ear. Dry speech reference calibrated to 65 dB SPL.',
        alignment='All conditions use the same time span. Omit the first 174 processed frames and the last 174 input frames. The warning override bypasses fitting and can have a shorter delay.',
        interpretation='Model estimates on generated scenes. No physical listening or population inference.',
        bootstrap=dict(method='Paired scenes with replacement. Percentile CI.',draws=q.BOOT_N,seed=q.BOOT_SEED),
        capture_sha256=h.sha(capture.read_bytes()),scores_sha256=h.sha((E/'scores.csv').read_bytes()),
        profiles_sha256=h.sha((E/'profiles.csv').read_bytes()),eval=summary(evals,SHORTS),demo=by_profile)
    h.save(E/'hearing.json',report)
    print(json.dumps(report['eval'],indent=2))
    for name,d in by_profile.items():
        print(name,d['earshot_minus']['unaided'])
    path=ROOT/'site/listen/profile-data.js'
    path.write_text('window.profilePairs='+json.dumps(pairs,separators=(',',':'),allow_nan=False)+';\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=2,choices=range(1,5))
    run(p.parse_args().workers)
