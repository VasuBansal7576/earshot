#!/usr/bin/env python3
"""Full-waveform PyTorch evaluation using unmodified upstream metric code.

AGC input generation is strictly causal. Figures use the upstream full-waveform
evaluation framing; demo_quality.py separately measures the actual 96-sample
streaming path, whose zero startup history shifts the STFT grid by 64 samples.
"""
import argparse,csv,json,time,collections,warnings
import numpy as np,soundfile as sf,torch
from common import *
from agc import calibrate,prepare_policy
from src.metrics.tse import Metrics,compute_metrics_tse

def summarize(rows):
 groups=collections.defaultdict(list)
 for row in rows:groups[(row['model'],row['checkpoint'],row['policy'],row['class'])].append(row)
 out=[]
 for key,rs in groups.items():
  r=dict(zip(['model','checkpoint','policy','class'],key));r['n']=len(rs)
  for metric in ['snr_i','si_snr_i','si_sdr_i']:
   v=np.array([x[metric] for x in rs]);r[metric+'_mean']=float(np.mean(v));r[metric+'_std']=float(np.std(v));r[metric+'_min']=float(np.min(v));r[metric+'_max']=float(np.max(v))
  out.append(r)
 return out

def main():
 p=argparse.ArgumentParser();p.add_argument('--models',nargs='+',default=['big','big5']);p.add_argument('--checkpoints',nargs='+',default=['best','last']);p.add_argument('--policies',nargs='+',default=['native','hot','rms','agc']);p.add_argument('--limit',type=int);p.add_argument('--tag',default='');p.add_argument('--target-rms',type=float);a=p.parse_args()
 warnings.filterwarnings('ignore',category=FutureWarning);torch.set_num_threads(2);torch.set_num_interop_threads(1)
 root=ROOT/'out/quality';manifest=json.loads((root/'set/manifest.json').read_text());target=calibrate() if a.target_rms is None else a.target_rms;records=[];suffix='-'+a.tag if a.tag else ''
 metrics=[Metrics(n) for n in ['snr_i','si_snr_i','si_sdr_i']]
 cache=[]
 for meta in manifest[:a.limit]:
  folder=root/'set'/f'{meta["id"]:03}';mix,sr=sf.read(folder/'mixture.wav',dtype='float32');gt,sr=sf.read(folder/'targets.wav',dtype='float32');variants={p:prepare_policy(mix,p,target) for p in a.policies};cache.append((meta,mix,gt,variants))
 start=time.perf_counter()
 for name in a.models:
  for checkpoint in a.checkpoints:
   m=load_model(name,checkpoint)
   for meta,mix,gt,variants in cache:
    active=meta['active_classes_sorted'];n=len(active);label=torch.zeros(1,20)
    for c in active:label[0,CLASSES.index(c)]=1
    for policy,(processed,gains) in variants.items():
     x=torch.from_numpy(processed.T.copy())[None]
     if name=='big':
      e=torch.zeros(2,20);e[0,17]=1;e[1,16]=1
      with torch.no_grad():y=m({'mixture':x.repeat(2,1,1),'embedding':e})['output'][:,0].numpy().T
      estimates={c:y[:,k]/gains for k,c in enumerate(['speech','siren'])}
     else:
      with torch.no_grad():y=m({'mixture':x,'embedding':label})['output'][0].numpy().T/gains[:,None]
      estimates={c:y[:,active.index(c)] for c in ['speech','siren']}
      total=compute_metrics_tse(torch.from_numpy(gt[:,:n].T.copy())[None],torch.from_numpy(y[:,:n].T.copy())[None],torch.from_numpy(mix.T.copy())[None],label,metrics)
      records.append({'model':name,'checkpoint':checkpoint,'policy':policy,'mixture':meta['id'],'class':'all_active','targets':n,**{k:float(v) for k,v in total.items()}})
     for c,estimate in estimates.items():
      truth=gt[:,active.index(c)].copy();base=mix.mean(axis=1).copy()
      r={'model':name,'checkpoint':checkpoint,'policy':policy,'mixture':meta['id'],'class':c,'targets':n}
      for metric in metrics:r[metric.name]=float(metric(torch.from_numpy(estimate.copy())[None,None],torch.from_numpy(truth)[None,None],torch.from_numpy(base)[None,None]))
      records.append(r)
     if meta['id']==0:
      for c,estimate in estimates.items():sf.write(root/f'check-{name}-{checkpoint}-{policy}-{c}{suffix}.wav',estimate,16000,subtype='FLOAT')
    print(name,checkpoint,'scene',meta['id'],'elapsed',round(time.perf_counter()-start,1),flush=True)
   partial=root/f'eval-{name}-{checkpoint}{suffix}.json';partial.write_text(json.dumps([r for r in records if r['model']==name and r['checkpoint']==checkpoint],indent=2))
   summary=summarize(records);(root/f'summary{suffix}.json').write_text(json.dumps(summary,indent=2))
   print(json.dumps([r for r in summary if r['model']==name and r['checkpoint']==checkpoint]),flush=True)
 (root/f'results{suffix}.json').write_text(json.dumps(records,indent=2));summary=summarize(records);(root/f'summary{suffix}.json').write_text(json.dumps(summary,indent=2))
 with (root/f'results{suffix}.csv').open('w') as f:
  writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
 print('Finished',len(records),'records',time.perf_counter()-start,flush=True)
if __name__=='__main__':main()
