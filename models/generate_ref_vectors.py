#!/usr/bin/env python3
"""2000 real blocks and complete state contracts for C/QNX production runners."""
import json,hashlib,math
from pathlib import Path
import numpy as np,soundfile as sf,torch
from common import *
from agc import SlowAGC
TARGET=0.00517173

def blob(folder,name,array):
 a=np.ascontiguousarray(array,dtype='<f4');path=folder/name;a.tofile(path)
 return {'file':name,'shape':list(a.shape),'dtype':'float32','byte_order':'little','bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
def state_layout(step):
 offset=0;layout=[]
 for name,t in zip(step.state_names,step.initial()):
  size=t.numel();layout.append({'name':name,'shape':list(t.shape),'offset_floats':offset,'count':size});offset+=size
 return layout,offset

def main():
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 audio,sr=sf.read(ROOT/'out/input_mix.wav',dtype='float32',always_2d=True);assert sr==16000 and len(audio)==2000*96
 blocks=audio.reshape(2000,96,2).transpose(0,2,1).copy();agc=SlowAGC(TARGET);initial_agc=np.array([agc.power,agc.gain_db],dtype='float32');initial_fifo=np.full(64,10**(agc.gain_db/20),dtype='float32');fifo=initial_fifo.copy();gains=[];processed=[];aligned=[]
 for x in blocks:
  y,g=agc.process(x.T.copy());processed.append(y.T.copy());gains.append(g);joined=np.concatenate([fifo,np.full(96,g,dtype='float32')]);aligned.append(joined[:96]);fifo=joined[96:].copy()
 processed=np.asarray(processed,dtype='float32');aligned=np.asarray(aligned,dtype='float32');final_agc=np.array([agc.power,agc.gain_db],dtype='float32')
 top=ROOT/'ref_vectors';top.mkdir(exist_ok=True);refs=[]
 for name in ['big','small']:
  folder=top/(name+'-last');folder.mkdir(exist_ok=True);model=load_model(name,'last');step=StreamingStep(model);direct=StreamingStep(model,direct=True);st=step.initial();sd=direct.initial();label=embedding(name);outputs=[];original=[];initial=np.concatenate([t.numpy().ravel() for t in st]);layout,size=state_layout(step)
  with torch.no_grad():
   for x in processed:
    t=torch.from_numpy(x.copy())[None];r=step(t,label,*st);st=r[1:];d=direct(t,label,*sd);sd=d[1:];outputs.append(r[0].numpy()[0,0]);original.append(d[0].numpy()[0,0])
  outputs=np.array(outputs,dtype='float32');original=np.array(original,dtype='float32');restored=outputs/aligned
  final=np.concatenate([t.numpy().ravel() for t in st]);files={}
  for key,filename,array in [('input','input.f32',blocks),('agc_gain','agc_gain.f32',np.asarray(gains)),('network_input','network_input.f32',processed),('neural_output','neural_output.f32',outputs),('aligned_gain','aligned_gain.f32',aligned),('output','output.f32',restored),('embedding','embedding.f32',label.numpy()),('initial_state','initial_state.f32',initial),('final_state','final_state.f32',final),('agc_initial','agc_initial.f32',initial_agc),('agc_final','agc_final.f32',final_agc),('gain_fifo_initial','gain_fifo_initial.f32',initial_fifo),('gain_fifo_final','gain_fifo_final.f32',fifo)]:files[key]=blob(folder,filename,array)
  initpipe=np.concatenate([initial,initial_agc,initial_fifo]);finalpipe=np.concatenate([final,final_agc,fifo]);files['initial_pipeline_state']=blob(folder,'initial_pipeline_state.f32',initpipe);files['final_pipeline_state']=blob(folder,'final_pipeline_state.f32',finalpipe)
  ck=ROOT/'downloads'/name/'checkpoints/last.pt';onnx=ROOT/'out'/f'{name}-last.onnx';err=float(np.max(np.abs(outputs-original)));resterr=float(np.max(np.abs((outputs-original)/aligned)));assert resterr<1e-4
  manifest={'schema':'earshot.streaming.ref-v1','model':name,'checkpoint':'last.pt','checkpoint_sha256':hashlib.sha256(ck.read_bytes()).hexdigest(),'onnx':str(onnx.relative_to(ROOT)),'onnx_sha256':hashlib.sha256(onnx.read_bytes()).hexdigest(),'blocks':2000,'sample_rate':16000,'block_size':96,'channels':2,'input_layout':'block-major, then channel-major planar 2x96 (C contiguous)','output_layout':'block-major 96 mono samples; no trimming or warmup removal','source_audio':'out/input_mix.wav','source_sha256':hashlib.sha256((ROOT/'out/input_mix.wav').read_bytes()).hexdigest(),'canonical_reference':'PyTorch fixed real DFT StreamingStep, last.pt; original FFT comparison also run over all2000 blocks','fft_reference_max_abs_neural_output':err,'fft_reference_max_abs_restored_output':resterr,'tolerance':{'criterion':'maximum absolute numerical difference <=1e-4, not byte-for-byte equality across floating-point implementations','audio':1e-4,'neural_state':1e-4},'agc':{'target_rms':TARGET,'initial_power_exact':.1**2,'initial_gain_db_exact':20*math.log10(TARGET/.1),'final_power_exact':agc.power,'final_gain_db_exact':agc.gain_db,'energy_tau_s':.5,'gain_tau_s':.5,'slew_db_per_second':12,'minimum_gain_db':-60,'maximum_gain_db':40,'gain_uses_previous_block_state':True,'state_file_order':['power','gain_db'],'update_precision':'double internally; arrays/gain/output stored float32','extra_lookahead':0},'gain_restore':{'delay_samples':64,'initial_fifo_value':float(initial_fifo[0]),'rule':'join previous64 gains + current96 repeated gain; divide neural output by joined[:96], then fifo=joined[96:]; startup output included','source_sample_index':'output block sample global n represents source sample n-64'},'neural_state_layout':layout,'neural_state_floats':size,'pipeline_state_layout':[{'section':'neural_state','offset_floats':0,'count':size},{'section':'agc_power_gain_db','offset_floats':size,'count':2},{'section':'gain_fifo','offset_floats':size+2,'count':64}],'files':files}
  (folder/'manifest.json').write_text(json.dumps(manifest,indent=2));refs.append({'model':name,'manifest':str((folder/'manifest.json').relative_to(ROOT))});print(name,'wrote2000blocks','neuralfloat',size,'FFT/restored error',err,resterr,flush=True)
 (top/'manifest.json').write_text(json.dumps({'schema':'earshot.streaming.ref-index-v1','models':refs},indent=2))
if __name__=='__main__':main()
