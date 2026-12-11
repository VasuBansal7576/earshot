#!/usr/bin/env python3
"""Independent state trajectories: original FFT PyTorch, matrix PyTorch, ORT."""
import argparse,json
import numpy as np,soundfile as sf,torch
from common import *
def snr(ref,out):return float(10*np.log10(np.sum(ref.astype('float64')**2)/max(np.sum((ref.astype('float64')-out)**2),1e-30)))
def main():
 p=argparse.ArgumentParser();p.add_argument('--models',nargs='+',default=['small','big','big5','big20']);p.add_argument('--blocks',type=int,default=500);p.add_argument('--checkpoint',choices=['best','last'],default='best');a=p.parse_args()
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 audio,sr=sf.read(ROOT/'out'/'input_mix.wav',dtype='float32',always_2d=True);assert sr==16000 and audio.shape[1]==2
 audio=np.pad(audio,((0,max(0,a.blocks*96-len(audio))),(0,0)))[:a.blocks*96]
 results=[]
 for name in a.models:
  m=load_model(name,a.checkpoint);direct=StreamingStep(m,direct=True);step=StreamingStep(m);stem=name if a.checkpoint=='best' else f'{name}-{a.checkpoint}'
  sd=direct.initial();sp=step.initial();so=[v.numpy().copy() for v in step.initial()];e=embedding(name);sess=ort_session(name,checkpoint=a.checkpoint)
  yd=[];yp=[];yo=[];state_max=0.
  with torch.no_grad():
   for i in range(a.blocks):
    x=torch.from_numpy(audio[i*96:(i+1)*96].T.copy()).unsqueeze(0)
    d=direct(x,e,*sd);v=step(x,e,*sp);o=sess.run(None,ort_feed(sess,x.numpy(),e.numpy(),so))
    sd=d[1:];sp=v[1:];so=o[1:]
    state_max=max(state_max,max(float(np.max(np.abs(t.numpy()-u))) for t,u in zip(sd,so)))
    yd.append(d[0].numpy());yp.append(v[0].numpy());yo.append(o[0])
  d=np.concatenate(yd,axis=-1);v=np.concatenate(yp,axis=-1);o=np.concatenate(yo,axis=-1)
  r={'model':name,'checkpoint':a.checkpoint,'blocks':a.blocks,'max_abs_onnx_vs_original_torch':float(np.max(np.abs(d-o))),'snr_db_onnx_vs_original_torch':snr(d,o),'max_abs_matrix_vs_fft_torch':float(np.max(np.abs(d-v))),'snr_db_matrix_vs_fft_torch':snr(d,v),'max_abs_all_states':state_max,'finite':bool(np.isfinite(o).all()),'signal_rms':float(np.sqrt(np.mean(d*d)))}
  # Compare one-shot upstream against streaming, accounting for explicit 64 sample startup delay.
  full=torch.from_numpy(np.pad(audio,((64,0),(0,0))).T.copy()).unsqueeze(0)
  with torch.no_grad(): offline=m({'mixture':full,'embedding':e})['output'].numpy()[...,:a.blocks*96]
  r['max_abs_stream_vs_offline_torch']=float(np.max(np.abs(d-offline)));r['snr_db_stream_vs_offline_torch']=snr(offline,d)
  sf.write(ROOT/'out'/f'{stem}_parity_pytorch.wav',d[0].T,16000,subtype='FLOAT');sf.write(ROOT/'out'/f'{stem}_parity_onnx.wav',o[0].T,16000,subtype='FLOAT')
  r['audio_pass']=r['finite'] and r['max_abs_onnx_vs_original_torch']<=1e-4 and r['snr_db_onnx_vs_original_torch']>=60
  r['state_pass']=r['max_abs_all_states']<=1e-4
  r['pass']=r['audio_pass'] and r['state_pass']
  results.append(r);print(json.dumps(r),flush=True)
 (ROOT/'out'/('parity.json' if a.checkpoint=='best' else f'parity-{a.checkpoint}.json')).write_text(json.dumps(results,indent=2))
 if not all(r['pass'] for r in results):raise SystemExit(1)
if __name__=='__main__':main()
