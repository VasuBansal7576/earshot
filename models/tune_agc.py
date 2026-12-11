#!/usr/bin/env python3
"""Select AGC level on 8 validation mixtures, never on test mixture metrics."""
import json,warnings
import numpy as np,soundfile as sf,torch
from common import *
from agc import prepare_policy
from src.metrics.tse import Metrics

def main():
 warnings.filterwarnings('ignore',category=FutureWarning);torch.set_num_threads(2);torch.set_num_interop_threads(1)
 root=ROOT/'out/quality';manifest=json.loads((root/'calibration/manifest.json').read_text());m=load_model('big','best');e=torch.zeros(2,20);e[0,17]=1;e[1,16]=1;metric=Metrics('si_snr_i');rows=[]
 for target in [.0015,.003,.005171728786081076,.008]:
  for meta in manifest:
   folder=root/'calibration'/f'{meta["id"]:03}';x,sr=sf.read(folder/'mixture.wav',dtype='float32');gt,sr=sf.read(folder/'targets.wav',dtype='float32');processed,gains=prepare_policy(x,'agc',target)
   with torch.no_grad():y=m({'mixture':torch.from_numpy(processed.T.copy())[None].repeat(2,1,1),'embedding':e})['output'][:,0].numpy().T/gains[:,None]
   for i,c in enumerate(['speech','siren']):
    truth=gt[:,meta['active_classes_sorted'].index(c)].copy();score=float(metric(torch.from_numpy(y[:,i].copy())[None,None],torch.from_numpy(truth)[None,None],torch.from_numpy(x.mean(1).copy())[None,None]));rows.append({'target_rms':target,'mixture':meta['id'],'class':c,'si_snr_i':score})
  print('target RMS',target,{c:float(np.mean([r['si_snr_i'] for r in rows if r['target_rms']==target and r['class']==c])) for c in ['speech','siren']},flush=True)
 scores={t:float(np.mean([r['si_snr_i'] for r in rows if r['target_rms']==t and r['class']=='speech'])) for t in [.0015,.003,.005171728786081076,.008]}
 chosen=max(scores,key=scores.get);result={'selected_target_rms':chosen,'selection_metric':'mean speech SI-SNRi on 8 validation-only mixtures, big/best.pt; 4 predeclared candidates','candidate_speech_means':scores,'rows':rows};(root/'agc-tuning.json').write_text(json.dumps(result,indent=2));print('selected',chosen,flush=True)
if __name__=='__main__':main()
