#!/usr/bin/env python3
"""Full 12-second large-model output at the level tested in quality controls."""
import json
import numpy as np,soundfile as sf,torch
from common import *
def main():
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 audio,sr=sf.read(ROOT/'out/input_mix.wav',dtype='float32',always_2d=True);N=len(audio);audio=np.pad(audio,((0,96),(0,0)))
 m=load_model('big');step=StreamingStep(m,direct=True);st=step.initial();sess=ort_session('big',1);so=[t.numpy().copy() for t in step.initial()];e=embedding('big');p=[];o=[];gain=.01
 with torch.no_grad():
  for i in range(0,len(audio)-95,96):
   x=torch.from_numpy(audio[i:i+96].T.copy())[None]*gain
   y=step(x,e,*st);st=y[1:];z=sess.run(None,ort_feed(sess,x.numpy(),e.numpy(),so));so=z[1:];p.append(y[0].numpy());o.append(z[0])
 p=np.concatenate(p,axis=-1)[0,0,64:64+N]/gain;o=np.concatenate(o,axis=-1)[0,0,64:64+N]/gain
 for name,y in [('big_gain0.01_speech_kept_pytorch',p),('big_gain0.01_speech_kept_onnx',o)]:sf.write(ROOT/'out'/f'{name}.wav',y,16000,subtype='FLOAT')
 target,_=sf.read(ROOT/'out/reference_speech_binaural.wav',dtype='float32');target=target.mean(axis=1);mix,_=sf.read(ROOT/'out/input_mix.wav',dtype='float32');mix=mix.mean(axis=1)
 def snr(y):return float(10*np.log10(np.sum(target.astype('float64')**2)/np.sum((y.astype('float64')-target)**2)))
 r={'model':'big','checkpoint':'best','input_gain':gain,'inverse_output_gain':1/gain,'duration_s':12,'input_snr_db':snr(mix),'output_snr_db':snr(o),'snri_db':snr(o)-snr(mix),'max_abs_ort_vs_original_torch':float(np.max(np.abs(p-o))),'parity_snr_db':float(10*np.log10(np.sum(p.astype('float64')**2)/np.sum((p.astype('float64')-o)**2))),'peak':float(np.max(np.abs(o))),'finite':bool(np.isfinite(o).all())}
 (ROOT/'out/scaled-audio.json').write_text(json.dumps(r,indent=2));print(json.dumps(r))
if __name__=='__main__':main()
