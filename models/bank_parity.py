"""Cross-check the two QNX bank implementations, including four independent histories."""
import sys,json
import torch
import numpy as np
import soundfile as sf
from common import ROOT,CLASSES,StreamingStep,load_model
from agc import prepare_policy
from balanced import GROUPS
sys.path.insert(0,str(ROOT.parent/'bridge'))
from studio import estimate
torch.set_num_threads(1)
d=ROOT.parent/'world/out/eval/scene_0003_park'
x,sr=sf.read(d/'mix_binaural.wav',dtype='float32')
assert sr==16000
x=x[:96*500]
scaled,gain=prepare_policy(x,'slow',.00517173,mic_boost=1)
scaled=np.pad(scaled,((0,96),(0,0)))
reports={}
for name in ['mlp5','big5']:
    result=estimate(x,name=='mlp5')
    net=StreamingStep(load_model(name,'last')).eval()
    reference=np.zeros_like(result)
    with torch.no_grad():
        for group in GROUPS:
            label=torch.zeros(1,20)
            label[0,group]=1
            state=net.initial()
            buf=[]
            for t in range(0,len(scaled),96):
                y,*state=net(torch.from_numpy(scaled[t:t+96].T.copy())[None],label,*state)
                buf.append(y[0].numpy())
            reference[group]=np.concatenate(buf,axis=1)[:,64:64+len(x)]/gain
    err=reference.astype(float)-result
    snr=10*np.log10(np.sum(reference**2)/np.sum(err**2))
    reports[name]=dict(blocks=len(x)//96,channels=len(result),max_abs=float(np.max(abs(err))),
                       snr_db=float(snr),max_abs_by_channel=np.max(abs(err),axis=1).tolist())
    print(name,snr,abs(err).max(),flush=True)
    (ROOT.parent/'docs/evidence/field/bank_parity.json').write_text(json.dumps(reports,indent=2)+'\n')
