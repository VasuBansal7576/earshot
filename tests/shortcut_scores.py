"""Score the frozen phone shortcuts on later mixtures, including unavailable banks."""
import argparse
import hashlib
from collections import Counter
import json
import subprocess
import sys

from meter_scores import E,ROOT,MARKS,sha,scores,evaluate
sys.path.insert(0,str(ROOT/'phone'))
import rank as shortcut


def replay(key,model):
    frames=[json.loads(s) for s in (E/(key+'_frames.jsonl')).read_text().splitlines()]
    predicted=[list(shortcut.rank(model,frame)) for frame in frames]
    browser=json.loads(subprocess.check_output(['node','tests/phone_rank.cjs',key],cwd=ROOT))
    assert predicted==browser, 'Phone function differs from reference'
    print('PASS',len(frames)*7,key,'updates agree with the offline reference',file=sys.stderr)
    return frames,predicted


def model_check():
    assert evaluate()==json.loads((E/'meters.json').read_text())
    model=shortcut.read()
    assert model['development']==sha(E/'meter_frames.jsonl')
    assert model['recipes']==sha(E/'meter_inputs.json')
    replay('meter',model)
    return model


def challenge():
    model=model_check()
    frames,decisions=replay('shortcut',model)
    dev=json.loads((E/'meter_inputs.json').read_text())
    inputs=json.loads((E/'shortcut_inputs.json').read_text())
    scenes=inputs['scenes']
    assert inputs['labels']==dev['labels'] and len(scenes)==len(frames)==100
    assert len({s['sha256'] for s in scenes+dev['scenes']})==300
    assert Counter(len(r['classes']) for r in scenes)=={i:20 for i in range(1,6)}
    assert Counter(k for r in scenes for k in r['classes'])=={i:15 for i in range(20)}
    rows=list(zip(scenes,frames,strict=True))
    for i,(src,capture) in enumerate(rows):
        assert src['seed']==capture['seed']==582010+i and src['split']=='challenge'
        assert src['sha256']==capture['input_sha256'] and capture['build_sha256']==sha(E/'build.json')
        assert capture['frames']==src['samples']==79968 and capture['ticks']>=833
        assert sorted(set(src['classes']))==src['classes']
        assert 0<=capture['full_polls']<=capture['polls'] and capture['guest_delacktime_ms']==1
        for mark,obs,guesses in zip(MARKS,capture['observations'],decisions[i],strict=True):
            if obs is not None:
                assert mark<=obs['block']<min(mark+42,834) and isinstance(obs['full'],bool)
                assert len(obs['db'])==20 and all(-240<=x<=100 for x in obs['db'])
            if not obs or not obs['full']:
                assert not guesses
            for k in guesses:
                assert obs['db'][k]>-63
    original=scores(rows,None)
    margin=scores(rows,3)
    learned=scores(rows,None,decisions)
    accepted=(all(learned[key]>max(original[key],margin[key]) for key in ('precision','f_half')) and
              learned['recall']>=margin['recall'] and learned['empty']<=learned['updates']//2)
    text=(ROOT/'phone/index.html').read_text()
    code=text[text.index('const shortcutModel='):text.index('// End shortcut model.')]
    return dict(rule='learned' if accepted else 'margin',labels=inputs['labels'],original=original,
        margin=margin,learned=learned,decisions=decisions,
        model_sha256=hashlib.sha256(code.encode()).hexdigest(),
        sources={name:sha(E/name) for name in ['SHORTCUT_PROTOCOL.md','shortcut_inputs.json',
                 'shortcut_frames.jsonl','meter_inputs.json','meter_frames.jsonl','build.json']})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--development-only',action='store_true')
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    if not __debug__:
        p.error('Use Python with assertions enabled')
    if args.development_only:
        model_check()
    else:
        result=challenge()
        path=E/'shortcuts.json'
        if args.check:
            assert result==json.loads(path.read_text())
            assert result['rule']=='learned' and (ROOT/'phone/index.html').read_text().count('const suggest=rankSounds();')==1, 'Unexpected deployed shortcut rule'
        else:
            path.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        for key in ('original','margin','learned'):
            print(key,{k:v for k,v in result[key].items() if k!='scene'})
        print('Selection',result['rule'])
