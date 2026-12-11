#!/usr/bin/env python3
"""Check scale sensitivity, upstream-preferred last checkpoints and class routing.

This is a small diagnostic clip, not a trained-distribution quality benchmark.
"""
import json
import numpy as np,soundfile as sf,torch
from common import *

def main():
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 audio,sr=sf.read(ROOT/'out'/'input_mix.wav',dtype='float32',always_2d=True);N=3*16000;audio=audio[:N]
 target,_=sf.read(ROOT/'out'/'reference_speech_binaural.wav',dtype='float32');target=target[:N].mean(axis=1)
 mix=audio.mean(axis=1)
 def snr(y):return float(10*np.log10(np.sum(target.astype('float64')**2)/np.sum((y.astype('float64')-target)**2)))
 tests=[(n,c,s) for n in ['small','big'] for c in ['best','last'] for s in [1.,.01]]
 tests += [(n,'best',s) for n in ['big5','big20'] for s in [1.,.01]]
 results=[]
 for name,ck,scale in tests:
  m=load_model(name,ck);e=torch.zeros(1,20);e[0,17]=1
  x=torch.from_numpy(audio.T.copy())[None]*scale
  with torch.no_grad():out=m({'mixture':x,'embedding':e})['output'].numpy()[0].T/scale
  channel=17 if name=='big20' else 0;y=out[:,channel]
  fn=f'{name}_{ck}_scale{scale:g}_speech_only_3s.wav';sf.write(ROOT/'out'/fn,y,16000,subtype='FLOAT')
  r={'model':name,'checkpoint':ck,'input_gain':scale,'output_inverse_gain':1/scale,'duration_s':3,'speech_only_embedding_index':17,'speech_output_channel':channel,'input_snr_db':snr(mix),'output_snr_db':snr(y),'snri_db':snr(y)-snr(mix),'speech_output_rms':float(np.sqrt(np.mean(y*y))),'file':fn}
  if name=='big20':r['channel_rms']=[float(v) for v in np.sqrt(np.mean(out*out,axis=0))]
  results.append(r);print(json.dumps(r),flush=True)
 (ROOT/'out'/'quality-controls.json').write_text(json.dumps(results,indent=2))
 # Correct the original exploratory score to match mean-of-ears training target.
 all_target,_=sf.read(ROOT/'out'/'reference_speech_binaural.wav',dtype='float32');all_target=all_target.mean(axis=1)
 all_mix,_=sf.read(ROOT/'out'/'input_mix.wav',dtype='float32');all_mix=all_mix.mean(axis=1)
 def score(y):return float(10*np.log10(np.sum(all_target.astype('float64')**2)/np.sum((y.astype('float64')-all_target)**2)))
 old=json.loads((ROOT/'out'/'audio-results.json').read_text());new=[]
 for row in old:
  y,_=sf.read(ROOT/'out'/f'{row["model"]}_speech_kept.wav',dtype='float32')
  row={k:v for k,v in row.items() if k not in ['input_snr_left_db','output_snr_vs_left_reference_db','snri_db']}
  row.update(reference='mean of both ears, matching upstream training target',input_snr_db=score(all_mix),output_snr_db=score(y),snri_db=score(y)-score(all_mix));new.append(row)
 (ROOT/'out'/'audio-results.json').write_text(json.dumps(new,indent=2))
if __name__=='__main__':main()
