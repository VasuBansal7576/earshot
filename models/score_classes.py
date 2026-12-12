"""Measure streaming checkpoints against actual labelled stems. No synthetic zeros for absent labels."""
from pathlib import Path
import argparse,csv,json
import numpy as np
import soundfile as sf
from agc import prepare_policy
from common import CLASSES, ROOT, ort_session, embedding

DEST = ROOT.parent/'docs/evidence/field'
MAPPING = {'speech':['target_speech','other_talker_1','other_talker_2','cafe_babble'],
           'birds_chirping':['birds'], 'siren':['siren_passing'], 'car_horn':['car_horn'],
           'music':['cafe_music','kitchen_music','room_music']}

def scores(ref,y):
    ref=ref.astype(float)-ref.mean()
    y=y.astype(float)-y.mean()
    energy=lambda a: np.sum(a*a)+1e-14
    projected=ref*np.sum(y*ref)/energy(ref)
    return 10*np.log10([energy(ref)/energy(y-ref), energy(projected)/energy(y-projected)])

def stream(session,name,x,labels=None):
    audio,gain=prepare_policy(x,'slow',.00517173,mic_boost=1)
    audio=np.pad(audio,((0,96),(0,0)))
    specs=session.get_inputs()
    feed={v.name:np.zeros(v.shape,np.float32) for v in specs}
    if labels is None:
        feed[specs[1].name]=embedding(name).numpy()
    else:
        feed[specs[1].name][0,labels]=1
    ys=[]
    for start in range(0,len(audio)-95,96):
        feed[specs[0].name]=audio[start:start+96].T.copy()[None]
        result=session.run(None,feed)
        ys.append(result[0][0])
        for v,a in zip(specs[2:],result[1:]):feed[v.name]=a
    return np.concatenate(ys,axis=1)[:,64:64+len(x)]/gain

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--guided',action='store_true')
    parser.add_argument('--mlp',action='store_true')
    parser.add_argument('--hybrid',action='store_true')
    args=parser.parse_args()
    if args.hybrid:args.mlp=True
    guided=args.guided or args.mlp
    base='mlp' if args.mlp else 'guided' if guided else 'separation'
    if args.hybrid:base='hybrid'
    models=['mlp5'] if args.mlp else ['big5'] if guided else ['big20','big']
    labels=[2,3,13,16,17] if guided else None
    DEST.mkdir(exist_ok=True,parents=True)
    scenes=sorted((ROOT.parent/'world/out/eval').glob('scene_*'))
    assert len(scenes)==200
    specialist=ort_session('small',1,'last') if args.hybrid else None
    rows=[]
    with (DEST/(base+'.csv')).open('w') as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(['model','scene','class','snri_db','si_snri_db'])
        for name in models:
            s=ort_session(name,1,'best' if name=='big20' else 'last')
            for i,d in enumerate(scenes):
                x,sr=sf.read(d/'mix_binaural.wav',dtype='float32')
                assert sr==16000
                pred=stream(s,name,x,labels)
                if specialist:pred[labels.index(17)]=stream(specialist,'small',x)[0]
                for label,files in MAPPING.items():
                    if name=='big' and label!='speech': continue
                    paths=[d/'stems'/(a+'.wav') for a in files]
                    refs=[sf.read(p)[0].mean(axis=1) for p in paths if p.exists()]
                    if not refs:continue
                    ref=sum(refs)
                    if np.max(abs(ref))<1e-7: continue
                    out=pred[labels.index(CLASSES.index(label)) if guided else CLASSES.index(label) if name=='big20' else 0]
                    delta=scores(ref,out)-scores(ref,x.mean(axis=1))
                    row=['hybrid' if args.hybrid else name,d.name,label,*delta]
                    rows.append(row);writer.writerow(row)
                if i%10==0:print(name,i,flush=True);f.flush()
    if args.hybrid:models=['hybrid']
    summary={}
    for name in models:
        summary[name]={}
        for label in CLASSES:
            a=np.array([r[-2:] for r in rows if r[0]==name and r[2]==label])
            summary[name][label]=dict(n=len(a),mean_db=a.mean(axis=0).tolist() if len(a) else None)
    (DEST/(base+'.json')).write_text(json.dumps(summary,indent=2)+'\n')
    for name in models:print(name,summary[name]['speech'])

if __name__=='__main__':main()
