"""Last 20 test-clean reader IDs in sorted order. Two targets and one absent control per pair."""
from voice_demo import *
import csv

def run():
    model=Voice()
    ids=sorted(p.name for p in RAW.iterdir() if p.is_dir())[20:40]
    def clips(who):
        paths=[p for p in sorted((RAW/who).glob('*/*.flac')) if sf.info(p).duration>4.6][:2]
        return [normalized(mono(p)[4000:68000]) for p in paths],[p.stem for p in paths]
    saved={i:clips(i) for i in ids}
    with (ROOT/'docs/evidence/field/voice_pairs.csv').open('w') as file:
        w=csv.writer(file,lineterminator="\n")
        w.writerow(['room_a','room_b','enrollment','absent','accepted','si_snri_db','intended_source_wins'])
        for i in range(0,len(ids),2):
            people=[saved[ids[(i+j)%len(ids)]] for j in range(3)]
            targets=[person[0][0] for person in people]
            mix=targets[0]+targets[1]
            sources=model.separate(mix)
            for k,(audio,files) in enumerate(people):
                delta=correct=''
                try:
                    y,r=model.select(sources,model.embed(audio[1]))
                    accept=True
                    if k<2:
                        delta=snr(y,targets[k])-snr(mix,targets[k])
                        correct=snr(y,targets[k])>snr(y,targets[1-k])
                except Uncertain:accept=False
                w.writerow([people[0][1][0],people[1][1][0],files[1],k==2,accept,delta,correct])
            file.flush()
            print(i,flush=True)
if __name__=='__main__':run()
