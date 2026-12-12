"""Stress enrollment with all six scene recipes, unrelated utterances and a missing speaker.
These proxy scores are before guest mixing. The conversations are scripted.
"""
import csv,json
from voice_demo import Voice,Uncertain,ROOT,RAW,RATE,mono,normalized,snr,sf,np,tukey
E=ROOT/'docs/evidence/field'
def enrollment(who,meta,n=1):
    paths=[p for p in sorted((RAW/who).glob('*/*.flac')) if p.name not in meta and sf.info(p).duration>4.6][:n]
    assert len(paths)==n
    return [(p.stem,normalized(mono(p)[4000:4000+4*RATE])) for p in paths]
def main():
    E.mkdir(parents=True,exist_ok=True)
    model=Voice()
    scenes=sorted((ROOT/'world/out/eval').glob('scene_*'))
    ids=sorted(p.name for p in RAW.iterdir() if p.is_dir())
    assert len(scenes)==200 and len(ids)>=40
    rows=[]
    with (E/'voice_rooms.csv').open('w') as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(['scene','mode','sample','selected','target_si_snri_db'])
        for i,scene in enumerate(scenes):
            text=(scene/'scene.json').read_text()
            meta=json.loads(text)
            who=next(s for s in meta['sources'] if s['id']=='target_speech')['source_info']['speaker_id']
            absent,bystander=[k for k in ids[i%len(ids):]+ids[:i%len(ids)] if f'/{k}/' not in text and k!=who][:2]
            primary=enrollment(who,text,3)
            wearer=enrollment(absent,text,3)
            other=enrollment(bystander,text)[0][1]
            mix=mono(scene/'mix_binaural.wav')
            ref=mono(scene/'stems/target_speech.wav')
            sources=model.separate(mix)
            for mode in ['manual','absent','partner']:
                selected=False;delta=None
                path,sample=primary[0] if mode=='manual' else wearer[0]
                try:
                    if mode=='partner':
                        # Vary which end of the exchange the bystander occupies.
                        order=[wearer[1][1],primary[1][1],wearer[2][1],primary[2][1]]
                        order.insert(0 if i%2==0 else 4,other)
                        turns=np.concatenate([np.r_[v[:RATE*2]*tukey(RATE*2,.03),np.zeros(6400)] for v in order])
                        embedding,_=model.partner(sample,turns.astype('float32'))
                    else:embedding=model.embed(sample)
                    y,_=model.select(sources,embedding)
                    selected=True
                    if mode!='absent':delta=snr(y,ref)-snr(mix,ref)
                except Uncertain:pass
                row=[scene.name,mode,path,selected,delta]
                writer.writerow(row);rows.append(row)
            f.flush()
            if i%10==0:print(i,flush=True)
    report={}
    for mode in ['manual','absent','partner']:
        trials=[r for r in rows if r[1]==mode]
        vals=[r[-1] for r in trials if r[-1] is not None]
        report[mode]=dict(attempts=len(trials),accepted=sum(r[3] for r in trials),improved=sum(x>0 for x in vals) if vals else None,
            mean_accepted_si_snri_db=float(np.mean(vals)) if vals else None)
    print(report)
    (E/'voice_rooms.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
