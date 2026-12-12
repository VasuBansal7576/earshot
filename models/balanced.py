"""A seeded development audit using the mini corpus. Do not treat repeated source clips as independent listeners."""
import argparse,csv,json
import numpy as np
import torch
from build_quality_set import DATA,SpeechSirenQuota,LoggedCIPIC
from score_classes import CLASSES,DEST,ROOT,ort_session,scores,stream

GROUPS=[[2,3,13,16,17],[0,1,4,8,9],[5,6,10,11,12],[7,14,15,18,19]]
class Quota(SpeechSirenQuota):
    def get_random_src_snippet(self,src_path,rng,threshold=True):
        # The mini split typically has a single file per class. The upstream
        # power gate may retry that same file 18,181 times before accepting
        # it. Take one snippet and keep the upstream per-source LUFS leveling.
        return super().get_random_src_snippet(src_path,rng,threshold=False)

    def get_random_fg_audio(self,rng,n_fg_sources):
        ids=[17,self.second]
        others=[i for i in range(20) if i not in ids]
        ids+=list(rng.choice(others,n_fg_sources-2,replace=False))
        labels=[CLASSES[i] for i in ids]
        sounds=[self.choose_random_fg_audio(label,rng) for label in labels]
        mask=torch.zeros(20)
        mask[ids]=1
        return sounds,labels,mask,labels,ids

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--hybrid',action='store_true')
    args=parser.parse_args()
    if args.hybrid:args.live=True
    name='mlp5' if args.live else 'big5'
    tag='balanced_live' if args.live else 'balanced'
    if args.hybrid:tag='balanced_hybrid'
    torch.set_num_threads(1)
    opts=json.loads((ROOT/'downloads/big5/config.json').read_text())['onflight_test_data_args']
    hrtf=str(DATA/'hrtf/CIPIC/test_hrtf.txt')
    opts.update(root_dataset_dir=str(DATA.parent),fg_sounds_dir=str(DATA/'scaper_fmt/test'),
        bg_sounds_dir=str(DATA/'bg_scaper_fmt/test'),noise_sounds_dir=str(DATA/'noise_scaper_fmt/test'),
        hrtf_list=hrtf,num_output_channels=5,target_multichannel=False,split='test',resampling_timeout=120.)
    ds=Quota(**opts)
    ds.multi_ch_simulator=LoggedCIPIC(hrtf,16000)
    assert ds.fg_sounds==CLASSES
    other=[i for i in range(20) if i!=17]
    specialist=ort_session('small',1,'last') if args.hybrid else None
    session=ort_session(name,1,'last')
    rows=[]
    with (DEST/(tag+'.csv')).open('w') as fp:
        writer=csv.writer(fp,lineterminator="\n")
        writer.writerow(['seed','label','snri_db','si_snri_db','hrtf','indices','sources'])
        for i in range(200):
            seed=80310+i
            np.random.seed(seed)
            ds.paths=[]
            ds.second=other[i%19]
            ds.num_fg_sounds_range=[2+i%4]*2
            inputs,targets=ds[seed]
            audio=inputs['mixture'].numpy().T
            ref=targets['target'].numpy()
            active=np.flatnonzero(inputs['label_vector'].numpy()).tolist()
            for group in GROUPS:
                # Independent banks with fixed masks. Omit unscored banks with no reference.
                classes=sorted(set(active)&set(group))
                if not classes:continue
                out=stream(session,name,audio,group)
                if specialist and 17 in group:out[group.index(17)]=stream(specialist,'small',audio)[0]
                for k in classes:
                    y=ref[active.index(k)]
                    assert np.any(y)
                    delta=scores(y,out[group.index(k)])-scores(y,audio.mean(axis=1))
                    row=[seed,CLASSES[k],*delta,ds.multi_ch_simulator.subject,
                         '|'.join(map(str,ds.multi_ch_simulator.indices)),'|'.join(ds.paths)]
                    writer.writerow(row)
                    rows.append(row)
            fp.flush()
            if i%5==0:print(i,len(rows),flush=True)
    result={}
    for label in CLASSES:
        gains=np.array([r[2:4] for r in rows if r[1]==label])
        result[label]=dict(n=len(gains),mean_db=gains.mean(axis=0).tolist(),median_db=np.median(gains,axis=0).tolist())
    (DEST/(tag+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(result['speech'])
if __name__=='__main__':main()
