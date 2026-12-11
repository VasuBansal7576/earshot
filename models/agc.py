"""C-reproducible causal 96-sample slow RMS AGC; same gain for both ears."""
import json,math
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from common import ROOT
@dataclass
class SlowAGC:
 target_rms:float
 block:int=96
 sr:int=16000
 energy_tau:float=.5
 gain_tau:float=.5
 max_db_per_second:float=12.
 initial_rms:float=.1
 def __post_init__(self):
  self.power=self.initial_rms**2
  self.gain_db=float(np.clip(20*math.log10(self.target_rms/self.initial_rms),-60,40))
  self.a=math.exp(-self.block/(self.sr*self.energy_tau));self.b=math.exp(-self.block/(self.sr*self.gain_tau))
 def process(self,x):
  # Decide this block's gain using state from preceding blocks only.
  desired=float(np.clip(20*math.log10(self.target_rms/math.sqrt(max(self.power,1e-12))),-60,40))
  limit=self.max_db_per_second*self.block/self.sr
  self.gain_db+=float(np.clip((1-self.b)*(desired-self.gain_db),-limit,limit))
  gain=10**(self.gain_db/20)
  y=x*gain
  self.power=self.a*self.power+(1-self.a)*float(np.mean(x.astype('float64')**2))
  return y,gain

def calibrate():
 rows=json.loads((ROOT/'out/quality/calibration/manifest.json').read_text())
 target=float(np.median([r['mixture_rms'] for r in rows]))
 p={'target_rms':target,'target_rms_dbfs':20*math.log10(target),'calibration':'median mixture RMS of 8 validation-split scenes, seeds 9000..9007','initial_rms':.1,'energy_tau_s':.5,'gain_tau_s':.5,'slew_db_per_second':12,'min_gain_db':-60,'max_gain_db':40,'block':96,'sample_rate':16000,'extra_lookahead_samples':0}
 (ROOT/'out/quality/agc-policy.json').write_text(json.dumps(p,indent=2));return target

def prepare_policy(x,policy,target,mic_boost=20.):
 """Return network input and total applied gain on original source timeline."""
 n=len(x)
 if policy=='native':return x.copy(),np.ones(n,dtype='float32')
 mic=x*mic_boost
 if policy=='hot':return mic,np.full(n,mic_boost,dtype='float32')
 if policy=='rms':
  gain=target/max(float(np.sqrt(np.mean(mic.astype('float64')**2))),1e-9)
  return (mic*gain).astype('float32'),np.full(n,mic_boost*gain,dtype='float32')
 agc=SlowAGC(target);processed=np.empty_like(x);gains=np.empty(n,dtype='float32')
 for start in range(0,n,96):
  block=mic[start:start+96]
  # Final partial block is zero-filled, just as the streaming pipeline flushes.
  pad=np.pad(block,((0,96-len(block)),(0,0)))
  y,g=agc.process(pad);processed[start:start+len(block)]=y[:len(block)];gains[start:start+len(block)]=mic_boost*g
 return processed,gains
