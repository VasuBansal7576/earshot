"""Recompute the directional study from published rows. No weights, source audio or VM needed."""
import argparse
import hashlib
import math
import re

import numpy as np
from evidence import FIELD,ROOT,lines,rows,read,sha,require

GROUPS=('head_on','slight_turn','diffuse','alone','off_axis','same_direction')
PROFILES=('mild','moderate','sloping_hf')
DEMOS=('cafe','street','kitchen','park','home_alone','talk_with_friend')
FIRST=771043


def validate_challenge(folder=FIELD):
    s=read(folder/'direction.json')
    m=read(ROOT/'direction/model.json')
    require(sha(ROOT/'direction/model.json')==s['model_sha256'] and
            m['parameters']==4027 and not m['settings']['quick'] and
            all(sha(ROOT/k)==v for k,v in m['source_sha256'].items()) and
            s['programs']['browser']==sha(ROOT/'site/listen/front.wasm') and
            s['delay']==64 and not s['hearing_score'] and not s['fit'],'Unexpected forward model')
    for key,counts in [('heads',[34,4,4]),('voices',[35,5,40])]:
        groups=[set(group[key]) for group in [m['train_inputs'],m['validation_inputs'],s]]
        require(list(map(len,groups))==counts and len(set.union(*groups))==sum(counts),'Overlapping '+key)
    require(set(s['heads'])=={'subject_012','subject_015','subject_017','subject_018'},'Wrong challenge heads')
    path=folder/'direction_trials.jsonl'
    examples=lines(path)
    durations=lines(folder/'direction_times.jsonl')
    require(sha(path)==s['trials_sha256'] and len(examples)==len(durations)==180 and
            len({r['data_sha256'] for r in examples})==180,'Expected all 180 examples')
    measures=[]
    for i,(r,t) in enumerate(zip(examples,durations,strict=True)):
        require(r['seed']==t['seed']==FIRST+i and r['index']==i and r['kind']==GROUPS[i%6] and
                r['head'] in s['heads'],'Wrong scene order or head')
        parts=r['utterances']
        require(len(parts)==len(r['angles']) and
            len({segment[0][0].split('-')[0] for segment in parts})==len(parts) and
            all(name.split('-')[0] in s['voices'] and offset>=0 for segment in parts for name,offset in segment),
            'Invalid speaker, position or cut')
        a,b=r['angles'][0],np.abs(r['angles'][1:])
        angled=lambda x: len(x)>0 and np.all((x>=30)&(x<=105))
        conditions=(a==0 and angled(b),5<=abs(a)<=13 and angled(b),abs(a)<=5 and len(b)==4 and angled(b),
            abs(a)<=10 and len(b)==0,42<=abs(a)<=64 and len(b)>0 and b[0]==0,
            a==0 and len(b)==1 and b[0]==0)
        require(conditions[i%6],'Incorrect geometry')
        t=t['nanoseconds']
        require(len(t)==1000 and all(type(d)==int and 0<d<10**10 for d in t) and
                hashlib.sha256(np.asarray(t,'<u8').tobytes()).hexdigest()==r['elapsed_sha256'],
                'Timing samples differ from the recording')
        measures.extend(t)
    x=np.array(measures)/1e6
    timing=s['timing']
    require(timing['periods']==len(x) and int((x>6).sum())==timing['over_6ms'] and
            np.allclose([timing[k] for k in ('p50_ms','p99_ms','max_ms')],np.percentile(x,[50,99,100]),
                atol=1e-10,rtol=1e-10),'Call times differ from published results')
    for platform in ('host','browser'):
        errors=[r[platform] for r in examples]
        peak=max(r['max_abs'] for r in errors)
        require(all(v['error']>=0 and v['signal']>0 and 0<=v['max_abs']<1e-4 for v in errors),
                'Invalid parity measurements')
        snr=10*math.log10(sum(v['signal'] for v in errors)/(sum(v['error'] for v in errors)+1e-24))
        require(snr>=80 and math.isclose(snr,s['parity'][platform]['snr_db'],abs_tol=1e-7) and
                peak==s['parity'][platform]['max_abs'],'Signal parity differs for '+platform)
    require(set(s['groups'])==set(GROUPS),'Wrong set of groups')
    for k in GROUPS:
        group=s['groups'][k]
        subset=[v for v in examples if v['kind']==k]
        a=np.array([v['before'] for v in subset])
        b=np.array([v['after'] for v in subset])
        d=b-a
        require(group['n']==30 and d.shape==(30,3) and np.isfinite(d).all() and
            all(np.allclose(group[key],value,atol=1e-10,rtol=1e-10) for key,value in
              [('before',a.mean(0)),('after',b.mean(0)),('mean',d.mean(0)),('median',np.median(d,axis=0)),
               ('better',(d>0).sum(0)),('worse',(d<0).sum(0))]),'Incorrect comparison in '+k)
    return examples


def paired(pairs,summary):
    require(len(pairs)==summary['n'],'Expected all listening cases')
    x={key:np.array([p[key] for p in pairs]) for key in ('unaided','speech','forward')}
    for k,a in x.items():
        require(np.all((0<=a)&(a<=1)) and math.isclose(summary['mean'][k],a.mean(),abs_tol=1e-10),'Invalid mean')
        if k=='forward':
            continue
        d=x['forward']-a
        ind=np.random.default_rng(0).integers(len(d),size=(10000,len(d)))
        ci=np.percentile(d[ind].mean(1),[2.5,97.5])
        r=summary['forward_minus'][k]
        require(r['higher']==int(sum(d>0)) and r['lower']==int(sum(d<0)) and
            np.allclose(ci,r['interval'],atol=1e-9,rtol=1e-9) and
            np.allclose([r[name] for name in ('change','median','best','worst')],
                [d.mean(),np.median(d),d.max(),d.min()],atol=1e-10,rtol=1e-10),'Incorrect forward comparison')


def validate_listening(examples,folder=FIELD):
    report=read(folder/'direction_hearing.json')
    require(report['reference_file_sha256']==sha(ROOT/'direction/reference.py') and
        report['bootstrap_seed']==0 and report['resamples']==10000 and all(
            report[k]==sha(folder/name) for k,name in [('scores_sha256','direction_scores.csv'),
            ('demo_sha256','profiles.csv'),('capture_sha256','direction_captures.json')]),'Changed listening data')
    scored=rows(folder/'direction_scores.csv')
    captured=read(folder/'direction_captures.json')['records']
    old={(r['scene'],r['profile']):r for r in rows(folder/'profiles.csv')}
    require(len(scored)==72 and len(captured)==54 and len(report['pairs'])==36,'Incomplete measurements')
    scores={(r['scene'],r['profile'],r['condition']):r for r in scored}
    records={(r['scene'],r['profile'],r['condition']):r for r in captured}
    require(len(scores)==72 and len(records)==54,'Duplicate measurement')
    challenge=sha(folder/'direction.json')
    runtime=sha(folder/'build.json')
    jobs=[(str(FIRST+i),'moderate',GROUPS[i%6]) for i in range(36) if i%6<3]
    jobs.extend((scene,profile,'demo') for scene in DEMOS for profile in PROFILES)
    for (scene,profile,group),item in zip(jobs,report['pairs'],strict=True):
        require((item['scene'],item['profile'],item['group'])==(scene,profile,group),'Wrong listening set')
        frames=480000 if group=='demo' else 96000
        conditions=('forward',) if group=='demo' else ('unaided','speech','forward')
        if group=='demo':
            original=old[scene,profile]
            require(item['unaided']==float(original['unaided']) and item['speech']==float(original['earshot']),
                    'Original demo score changed')
        ref=set()
        raw=set()
        for key in conditions:
            row=scores[scene,profile,key]
            ref.add(row['reference_sha256'])
            require(item[key]==float(row['haspi']) and int(row['frames'])==frames-174 and
                int(row['skip'])==(0 if key=='unaided' else 174) and
                int(row['seed'])==int(hashlib.md5(scene.encode()).hexdigest(),16)%10**8 and
                re.fullmatch('[a-f0-9]{64}',row['pcm_sha256']),'Different interval, seed or listening score')
            if key=='unaided':
                continue
            r=records[scene,profile,key]
            raw.add((r['input_sha256'],r['reference_sha256']))
            require(r['voice_db']==0 and r['room_db']==-14 and r['delay']==174 and
                r['config']==('sloping' if profile=='sloping_hf' else profile) and r['sr']==16000 and
                r['build_sha256']==runtime and r['direction_sha256']==challenge and r['frames']==frames and
                0<r['peak']<=10**(-6/20)+1e-7 and set(r['candidate'])=={'RAW','SMALL','BIG'} and
                sum(r['candidate'].values())*96==frames and min(r['candidate'].values())>=0 and
                0<=r['midstream_holds']<=r['held_ticks'] and 0<=r['warning']+r['missing']<=frames//96 and
                (r['estimate_sha256'] is None)==(key=='speech'),'Different audio graph or candidate')
            if key=='forward' and group!='demo':
                require(r['estimate_sha256']==examples[int(scene)-FIRST]['qnx_sha256'],'Different spatial estimate')
        require(len(ref)==len(raw)==1,'Unpaired input')
    paired(report['pairs'][:18],report['challenge'])
    for name in GROUPS[:3]:
        paired([p for p in report['pairs'] if p['group']==name],report['groups'][name])
    for profile in PROFILES:
        paired([p for p in report['pairs'][18:] if p['profile']==profile],report['demo'][profile])
    return report


def validate_player(report,folder=FIELD):
    """Bind every scored QNX clip to the public player and the trimmed metric."""
    import soundfile as sf
    site=ROOT/'site'
    data=read(site/'listen/front-data.json')
    require(data['hearing']==report and data['hearing_sha256']==sha(folder/'direction_hearing.json') and
            data['source']==sha(folder/'direction.json'),'Listening player differs from the evidence')
    scores={(r['scene'],r['condition']):r for r in rows(folder/'direction_scores.csv') if r['scene'].isdigit()}
    records={(r['scene'],r['condition']):r for r in read(folder/'direction_captures.json')['records']
             if r['scene'].isdigit()}
    require(len(data['rooms'])==180 and len(records)==36 and len(scores)==54,'Wrong number of public comparisons')
    for i,room in enumerate(data['rooms']):
        seed=str(FIRST+i)
        names={'target','room'}
        if i<36 and i%6<3:
            names.update(['speech','forward'])
        require(str(room['seed'])==seed and room['kind']==GROUPS[i%6] and set(room['files'])==names,
                'Mislabeled player row')
        for k,f in room['files'].items():
            metric=k in ('speech','forward')
            path='audio/front/'+seed+'-'+k+('.wav' if metric else '.flac')
            require(path==f['path'] and sha(site/path)==f['sha256'],'Changed player file '+path)
            if not metric:
                continue
            y,sr=sf.read(site/path,dtype='float32')
            r=records[seed,k]
            require(sr==16000 and y.shape==(96000,2) and
                    hashlib.sha256(y.astype('<f4',copy=False).tobytes()).hexdigest()==r['output_sha256'] and
                    hashlib.sha256(y[174:].astype('<f4',copy=False).tobytes()).hexdigest()==scores[seed,k]['pcm_sha256'] and
                    room['decisions'][k]==dict(holds=r['held_ticks'],warnings=r['warning'],backup=1000-r['candidate']['BIG']),
                    'Different returned audio or trim '+path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--signals-only',action='store_true')
    parser.add_argument('--player',action='store_true')
    args=parser.parse_args()
    examples=validate_challenge()
    print('PASS 180 rooms, 180,000 QNX call times, six groups, browser and Mac parity')
    if not args.signals_only:
        report=validate_listening(examples)
        print('PASS 54 captures, 72 scores and the original 18 demo comparisons')
        if args.player:
            validate_player(report)
            print('PASS all 396 public audio files and 36 sample-exact QNX comparison intervals')
