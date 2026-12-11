#!/usr/bin/env python3
"""Wall-clock ORT CPU session.run: block + all state round trips included."""
import argparse,json,time,platform,subprocess
import numpy as np,soundfile as sf
from common import *
def main():
 p=argparse.ArgumentParser();p.add_argument('--models',nargs='+',default=['small','big','big5','big20']);p.add_argument('--threads',nargs='+',type=int,default=[1,2]);p.add_argument('--blocks',type=int,default=10000);p.add_argument('--warmup',type=int,default=300);p.add_argument('--tag',default='');p.add_argument('--checkpoint',choices=['best','last'],default='best');a=p.parse_args()
 if a.checkpoint!='best' and not a.tag:a.tag='-'+a.checkpoint
 audio,sr=sf.read(ROOT/'out'/'input_mix.wav',dtype='float32',always_2d=True);assert sr==16000
 blocks=[audio[i:i+96].T.copy()[None] for i in range(0,len(audio)-95,96)];results=[]
 for name in a.models:
  m=load_model(name,a.checkpoint);step=StreamingStep(m);e=embedding(name).numpy()
  for threads in a.threads:
   sess=ort_session(name,threads,a.checkpoint);state=[v.numpy().copy() for v in step.initial()];names=[i.name for i in sess.get_inputs()]
   feed=dict(zip(names,[blocks[0],e,*state]))
   for i in range(a.warmup):
    feed['audio']=blocks[i%len(blocks)];out=sess.run(None,feed);feed.update(zip(names[2:],out[1:]))
   timings=np.empty(a.blocks,dtype='int64')
   for i in range(a.blocks):
    feed['audio']=blocks[i%len(blocks)];start=time.perf_counter_ns();out=sess.run(None,feed);feed.update(zip(names[2:],out[1:]));timings[i]=time.perf_counter_ns()-start
   ms=timings/1e6
   r={'model':name,'checkpoint':a.checkpoint,'threads':threads,'blocks':a.blocks,'warmup':a.warmup,'p50_ms':float(np.percentile(ms,50)),'p99_ms':float(np.percentile(ms,99)),'max_ms':float(ms.max()),'mean_ms':float(ms.mean()),'over_3ms':int((ms>3).sum()),'over_6ms':int((ms>6).sum()),'cpu_provider':sess.get_providers(),'os':platform.platform(),'arch':platform.machine(),'timestamp_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
   np.save(ROOT/'out'/f'bench{a.tag}-{name}-{threads}t-ns.npy',timings);results.append(r);print(json.dumps(r),flush=True)
   (ROOT/'out'/f'bench{a.tag}.json').write_text(json.dumps(results,indent=2))
if __name__=='__main__':main()
