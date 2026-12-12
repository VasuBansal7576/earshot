#!/usr/bin/env python3
"""Continuous PyTorch neural references; loop source input, NEVER reset state."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np,torch
from common import ROOT,load_model,StreamingStep,embedding
p=argparse.ArgumentParser();p.add_argument('--blocks',type=int,default=10000);p.add_argument('--models',nargs='+',default=['big','small']);a=p.parse_args()
torch.set_num_threads(1);torch.set_num_interop_threads(1)
for name in a.models:
 src=ROOT/'ref_vectors'/f'{name}-last';dest=ROOT/'ref_vectors'/f'{name}-last-long';dest.mkdir(exist_ok=True)
 x=np.fromfile(src/'network_input.f32',dtype='<f4').reshape(-1,2,96)
 step=StreamingStep(load_model(name,'last'));state=step.initial();emb=embedding(name)
 out=np.empty((a.blocks,96),dtype='<f4')
 with torch.no_grad():
  for i in range(a.blocks):
   r=step(torch.from_numpy(x[i%len(x)].copy())[None],emb,*state);state=r[1:];out[i]=r[0].numpy().reshape(96)
   if (i+1)%1000==0:print(name,i+1,flush=True)
 out.tofile(dest/'neural_output.f32');np.concatenate([s.numpy().reshape(-1) for s in state]).astype('<f4').tofile(dest/'final_state.f32')
 records={}
 # Never include an earlier QNX comparison in the independent PyTorch manifest.
 for f in (dest/'neural_output.f32',dest/'final_state.f32'):
  records[f.name]={'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}
 m={'blocks':a.blocks,'model':name,'checkpoint':'last.pt','source_manifest':str(src.relative_to(ROOT)/'manifest.json'),'input':'loop network_input.f32 modulo2000; initial state zero once; never reset at loop boundaries','canonical':'PyTorch fixedDFT StreamingStep, speech17','files':records}
 (dest/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
