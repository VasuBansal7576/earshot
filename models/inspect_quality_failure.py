#!/usr/bin/env python3
"""Preserve the worst speech example for the best median-AGC checkpoint."""
import json
import numpy as np,soundfile as sf,torch
from common import *
from agc import prepare_policy

def main():
 torch.set_num_threads(2);root=ROOT/'out/quality';rows=json.loads((root/'eval-big-last.json').read_text());r=min((v for v in rows if v['class']=='speech' and v['policy']=='agc'),key=lambda v:v['si_snr_i']);folder=root/'set'/f'{r["mixture"]:03}'
 x,sr=sf.read(folder/'mixture.wav',dtype='float32');gt,sr=sf.read(folder/'targets.wav',dtype='float32');meta=json.loads((folder/'metadata.json').read_text());target=json.loads((root/'agc-policy.json').read_text())['target_rms'];processed,gains=prepare_policy(x,'agc',target)
 m=load_model('big','last')
 with torch.no_grad():y=m({'mixture':torch.from_numpy(processed.T.copy())[None],'embedding':embedding('big')})['output'][0,0].numpy()/gains
 truth=gt[:,meta['active_classes_sorted'].index('speech')];master=.8/max(np.max(np.abs(x)),np.max(np.abs(truth)),np.max(np.abs(y)))
 out=root/'failure-example';out.mkdir(exist_ok=True)
 for name,z in [('mixture',x),('reference_speech',truth),('extracted_speech',y)]:sf.write(out/(name+'.wav'),z*master,16000,subtype='PCM_24')
 r.update(metadata=meta,master_gain_for_all= float(master),input_speech_rms=float(np.sqrt(np.mean(truth*truth))),extracted_rms=float(np.sqrt(np.mean(y*y))),policy_target_rms=target)
 (out/'metadata.json').write_text(json.dumps(r,indent=2));print(json.dumps({k:r[k] for k in ['mixture','si_snr_i','snr_i','input_speech_rms','extracted_rms']}))
if __name__=='__main__':main()
