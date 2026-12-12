"""Repeatable two-reader demo. Separate utterances for enrollment, turns and overlapping test."""
import argparse
from voice import *
from scipy.signal.windows import tukey
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'world/assets/librispeech/LibriSpeech/test-clean'
OUT=ROOT/'models/out/voice/demo'
OUT.mkdir(parents=True,exist_ok=True)
used={}
def take(person,index,seconds):
    paths=[p for p in sorted((RAW/str(person)).glob('*/*.flac')) if sf.info(p).duration>=seconds+.5]
    p=paths[index]
    if p.stem in used:raise ValueError(p.stem)
    used[p.stem]=seconds
    x=mono(p)[4000:4000+int(seconds*RATE)]
    return normalized(x*tukey(len(x),.025))
def snr(y,ref):
    proj=ref*((y@ref)/(ref@ref))
    return float(10*np.log10((proj@proj)/np.sum((y-proj)**2)))
def demo(samples_only=False):
    a,b,me=61,121,1089
    x,y=[take(i,0,6) for i in (a,b)]
    mix=x+y
    samples=[take(i,0 if i==me else 1,4) for i in (a,b,me)]
    exchange=np.concatenate([np.r_[take(person,idx,2),np.zeros(6400,dtype=np.float32)]
                         for person,idx in [(b,2),(me,2),(a,2),(me,3),(a,3)]])
    for key,data in zip(['mix','a','b','me','exchange'],[mix,*samples,exchange]):
        sf.write(OUT/f'{key}.wav',data,RATE,subtype='FLOAT')
    model=Voice()
    t=time.monotonic();sources=model.separate(mix)
    report={'utterances':used,'separation_seconds':time.monotonic()-t,'duration_s':6,'results':{}}
    for name,sample,ref in zip(['a','b','absent','auto'],[*samples,samples[-1]],[x,y,None,x]):
        details={}
        if name=='auto':v,details=model.partner(sample,exchange)
        else:v=model.embed(sample)
        try:out,sel=model.select(sources,v)
        except Uncertain as e:
            print(name,str(e),[float(v@model.embed(s)) for s in sources],flush=True)
            report['results'][name]={'rejected':True};continue
        print(name,sel,details,flush=True)
        if ref is not None:
            sel.update(si_snri_db=snr(out,ref)-snr(mix,ref))
            sf.write(OUT/f'focus-{name}.wav',out,RATE,subtype='FLOAT')
        report['results'][name]={**details,**sel}
    print(report,flush=True)
    if not samples_only:
        (ROOT/'docs/evidence/field/voice.json').write_text(json.dumps(report,indent=2)+'\n')
    if any(name not in report['results'] or report['results'][name].get('rejected')
           for name in ('a','b','auto')):
        raise RuntimeError("Two-reader demo could not produce all voices")
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--samples-only',action='store_true',help='Prepare local sounds without replacing archived scores')
    demo(parser.parse_args().samples_only)
