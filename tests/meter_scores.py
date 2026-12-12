"""Select one distance from the strongest meter on 100 mixtures, then score 100 more.

Each clip has 1 to 5 labelled foreground classes. Count a proposed label only
if that class appears in the clip's foreground list. These are not frame-level
annotations. A background-only match counts as a false suggestion. The same
mini-corpus source files occur in both splits.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'docs/evidence/field'
FLOOR=-63
MARGINS=(None,3,6,9,12,15,18,21,24,27,30,36)
MARKS=[83+117*i for i in range(7)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rank(observation, margin):
    if not observation or not observation['full']:
        return []
    levels=observation['db']
    threshold=max(levels)-margin if margin is not None else -121
    candidates=[i for i,level in enumerate(levels) if level>FLOOR and level>=threshold]
    return sorted(candidates,key=lambda k:-levels[k])[:3]


def scores(rows,margin,decisions=None):
    shown=hits=available=first=total=empty=missing=0
    classes=[Counter() for _ in range(20)]
    for index,(item,record) in enumerate(rows):
        truth=set(item['classes'])
        seen=set()
        for frame,observation in enumerate(record['observations']):
            top=(rank(observation,margin) if decisions is None else decisions[index][frame])
            seen.update(top)
            shown+=len(top)
            hits+=len(truth.intersection(top))
            first+=int(bool(top) and top[0] in truth)
            empty+=int(not top)
            missing+=int(not observation or not observation['full'])
            total+=1
            available+=len(truth)
        for i,c in enumerate(classes):
            c['present']+=int(i in truth)
            c['proposed']+=int(i in seen)
            c['tp']+=int(i in truth and i in seen)
            c['tn']+=int(i not in truth and i not in seen)
    ratio=lambda a,b: a/b if b else 0.
    tp=sum(c['tp'] for c in classes)
    tn=sum(c['tn'] for c in classes)
    proposed=sum(c['proposed'] for c in classes)
    present=sum(c['present'] for c in classes)
    return dict(scenes=len(rows),updates=total,empty=empty,missing_banks=missing,
                displayed=shown,matched=hits,precision=ratio(hits,shown),
                first_correct=first,first_hit_rate=ratio(first,total-empty),
                recall=ratio(hits,available),f_half=ratio(1.25*hits,.25*available+shown),
                scene=dict(classes=classes,proposed=proposed,present=present,hits=tp,
                           precision=ratio(tp,proposed),recall=ratio(tp,present),
                           accuracy=ratio(tp+tn,len(rows)*20)))


def evaluate():
    manifest=E/'meter_inputs.json'
    stream=E/'meter_frames.jsonl'
    sources=json.loads(manifest.read_text())
    labels=sources['labels']
    items=sources['scenes']
    records=list(map(json.loads,stream.read_text().splitlines()))
    rows=list(zip(items,records,strict=True))
    build=sha(E/'build.json')
    assert len(labels)==len(set(labels))==20 and len(set(m['seed'] for m in items))==len(rows)==200
    assert len({m['sha256'] for m in items})==200
    for i,(item,record) in enumerate(rows):
        assert item['seed']==record['seed']==481250+i
        assert item['split']==('calibration' if i<100 else 'evaluation')
        assert record['input_sha256']==item['sha256'] and record['build_sha256']==build
        assert item['samples']==record['frames']==833*96 and record['ticks']>=833
        assert sorted(set(item['classes']))==item['classes'] and 1<=len(item['classes'])<=5
        assert record['polls']>=record['full_polls']>=0
        for mark,x in zip(MARKS,record['observations'],strict=True):
            if x is None:
                continue
            assert mark<=x['block']<min(834,mark+42) and isinstance(x['full'],bool)
            # qnx/src/common.c converts amplitudes just above 1e-12 to −240 dB.
            # An incomplete bank can contain those values. It never proposes labels.
            assert len(x['db'])==20 and all(-240<=n<=100 for n in x['db'])
    for split in (rows[:100],rows[100:]):
        assert Counter(len(r['classes']) for r,_ in split)=={i:20 for i in range(1,6)}
        assert Counter(k for r,_ in split for k in r['classes'])=={i:15 for i in range(20)}
    calibration=[dict(margin=m,**scores(rows[:100],m)) for m in MARGINS]
    # Favor fewer wrong suggestions. Ties retain the original setting.
    choice=max(calibration,key=lambda x:x['f_half'])['margin']
    return dict(inputs_sha256=sha(manifest),frames_sha256=sha(stream),labels=labels,
        rule='Rank the three strongest estimates above the floor. Hide estimates more than the selected margin below the strongest.',
        splits='100 calibration and 100 evaluation mixtures, repeated mini-corpus clips. Same five foreground counts per split.',
        truth='Label appears anywhere in the five-second foreground recipe. No time annotation. Background alone counts as absent.',
        marks=MARKS, floor_dbfs=FLOOR, margin_db=choice,
        objective='Maximize F0.5 on the first 700 polls. Empty banks make no suggestions.',
        calibration=calibration, baseline=scores(rows[100:],None), evaluation=scores(rows[100:],choice))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=evaluate()
    path=E/'meters.json'
    if args.check:
        assert json.loads(path.read_text())==result
    else:
        path.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('Margin in dB',result['margin_db'])
    for name in ('baseline','evaluation'):
        print(name,{k:v for k,v in result[name].items() if k!='scene'})
