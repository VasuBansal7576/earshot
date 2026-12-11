#!/usr/bin/env python3
"""Use the original checkpoint-era generator, with speech+siren quota sampling only."""
import argparse,json,random,sys
from pathlib import Path
import numpy as np,soundfile as sf,torch
from common import ROOT,CLASSES
from src.datasets.MisophoniaDataset import MisophoniaDataset
from src.datasets.multi_ch_simulator import CIPICSimulator

DATA=ROOT/'downloads/quality/BinauralCuratedDataset_mini'
OUT=ROOT/'out/quality/set'
class LoggedCIPIC(CIPICSimulator):
 def simulate(self,srcs,noise,seed=None,face_to_face_idx=None):
  self.indices=[];self.subject=str(Path(random.Random(seed).choice(self.sofa_files)).name)
  return super().simulate(srcs,noise,seed,face_to_face_idx)
 def _convolve(self,src,hrtf,idx):
  self.indices.append(int(idx));return super()._convolve(src,hrtf,idx)
class SpeechSirenQuota(MisophoniaDataset):
 def sample_snippet(self,path,rng,as_mono=True):
  result=super().sample_snippet(path,rng,as_mono)
  if result is not None:self.paths.append(str(Path(path).relative_to(DATA)))
  return result
 def get_random_fg_audio(self,rng,n_fg_sources):
  indices=[CLASSES.index('speech'),CLASSES.index('siren')]
  remaining=[i for i in range(20) if i not in indices]
  indices += list(rng.choice(remaining,n_fg_sources-2,replace=False))
  audio=[];labels=[];onehot=torch.zeros(20)
  for idx in indices:
   label=self.fg_sounds[idx];x=self.choose_random_fg_audio(label,rng);assert x is not None
   audio.append(x);labels.append(label);onehot[idx]=1
  return audio,labels,onehot,labels,indices

def build(count=24,split='test',start_seed=10000,tag='set'):
 torch.set_num_threads(1)
 cfg=json.loads((ROOT/'downloads/big5/config.json').read_text())
 kw=cfg['onflight_test_data_args'].copy();kw.update(root_dataset_dir=str(DATA.parent),fg_sounds_dir=str(DATA/f'scaper_fmt/{split}'),bg_sounds_dir=str(DATA/f'bg_scaper_fmt/{split}'),noise_sounds_dir=str(DATA/f'noise_scaper_fmt/{split}'),hrtf_list=str(DATA/f'hrtf/CIPIC/{split}_hrtf.txt'),num_output_channels=5,target_multichannel=False,split=split,resampling_timeout=120.0)
 ds=SpeechSirenQuota(**kw);ds.multi_ch_simulator=LoggedCIPIC(str(DATA/f'hrtf/CIPIC/{split}_hrtf.txt'),16000)
 output=OUT.parent/tag;output.mkdir(parents=True,exist_ok=True);rows=[]
 for i in range(count):
  # Core generator uses global np.random for SNR draws; seed it explicitly too.
  seed=start_seed+i;np.random.seed(seed);ds.paths=[];ds.num_fg_sounds_range=[2+i%4,2+i%4]
  inputs,targets=ds[seed];mix=inputs['mixture'].numpy().T;target=targets['target'].numpy().T
  d=output/f'{i:03}';d.mkdir(exist_ok=True);sf.write(d/'mixture.wav',mix,16000,subtype='FLOAT');sf.write(d/'targets.wav',target,16000,subtype='FLOAT')
  active=[CLASSES[j] for j in np.where(inputs['label_vector'].numpy()>0)[0]]
  levels=np.random.RandomState(seed)
  row={'id':i,'seed':seed,'duration_s':5,'active_classes_sorted':active,'paths':ds.paths,'hrtf_subject':ds.multi_ch_simulator.subject,'hrtf_indices':ds.multi_ch_simulator.indices,'foreground_lufs':float(-50+levels.uniform(5,15)),'background_lufs':float(-50+levels.uniform(0,10)),'noise_lufs':-50,'target_definition':'mean of ears; first active-class-count channels in sorted class order','mixture_rms':float(np.sqrt(np.mean(mix*mix))),'mixture_rms_dbfs':float(20*np.log10(np.sqrt(np.mean(mix*mix)))),'peak':float(np.max(np.abs(mix))),'requested_fg':2+i%4}
  (d/'metadata.json').write_text(json.dumps(row,indent=2));rows.append(row);print(i,active,row['mixture_rms_dbfs'],flush=True)
 (output/'manifest.json').write_text(json.dumps(rows,indent=2));rms=[r['mixture_rms'] for r in rows];print('median RMS',np.median(rms), 'dBFS',20*np.log10(np.median(rms)),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--count',type=int,default=24);p.add_argument('--split',default='test');p.add_argument('--start-seed',type=int,default=10000);p.add_argument('--tag',default='set');a=p.parse_args();build(a.count,a.split,a.start_seed,a.tag)
