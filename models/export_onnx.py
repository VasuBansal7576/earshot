#!/usr/bin/env python3
"""Export complete one-block model including sample history and all neural state."""
import argparse,json,traceback
import torch,onnx
from common import ROOT,load_model,StreamingStep,embedding

def main():
 p=argparse.ArgumentParser();p.add_argument('--models',nargs='+',default=['small','big','big5','big20']);p.add_argument('--try-direct',action='store_true');p.add_argument('--checkpoint',choices=['best','last'],default='best');a=p.parse_args()
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 for name in a.models:
  model=load_model(name,a.checkpoint);stem=name if a.checkpoint=='best' else f'{name}-{a.checkpoint}'
  if a.try_direct:
   direct=StreamingStep(model,direct=True).eval()
   try:
    torch.onnx.export(direct,(torch.zeros(1,2,96),embedding(name),*direct.initial()),str(ROOT/'out'/f'{name}-direct.onnx'),opset_version=18,dynamo=False)
   except Exception:
    (ROOT/'logs'/f'{name}-direct-export-error.txt').write_text(traceback.format_exc())
    print(name,'direct export failed; see logs',flush=True)
  step=StreamingStep(model).eval();initial=step.initial()
  inputs=['audio','embedding',*step.state_names];outputs=['output',*['next_'+n for n in step.state_names]]
  path=ROOT/'out'/f'{stem}.onnx'
  with torch.no_grad():
   torch.onnx.export(step,(torch.zeros(1,2,96),embedding(name),*initial),str(path),input_names=inputs,output_names=outputs,opset_version=18,dynamo=False)
  onnx.checker.check_model(str(path))
  meta={'model':name,'checkpoint':a.checkpoint,'params':sum(v.numel() for v in model.parameters()),'layers':model.tfgridnet.n_layers,'nI':model.nI,'nO':model.nO,'sample_rate':16000,'chunk':96,'lookahead':64,'lookback':96,'fft':256,'inputs':[{'name':n,'shape':list(t.shape),'dtype':'float32'} for n,t in zip(inputs,[torch.zeros(1,2,96),embedding(name),*initial])],'outputs':outputs}
  (ROOT/'out'/f'{stem}-interface.json').write_text(json.dumps(meta,indent=2));print(stem,json.dumps(meta),flush=True)
if __name__=='__main__':main()
