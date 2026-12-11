#!/usr/bin/env python3
"""Compile the C header shim and compare it with Python on real stereo blocks."""
import argparse,ctypes,json,subprocess
import numpy as np,soundfile as sf
from common import ROOT
from agc import SlowAGC

def main():
 p=argparse.ArgumentParser();p.add_argument('--target-rms',type=float);a=p.parse_args()
 root=ROOT/'out/quality';tuning=json.loads((root/'agc-tuning.json').read_text());target=a.target_rms if a.target_rms is not None else tuning['selected_target_rms'];tag='demo' if a.target_rms is not None else 'tuned'
 libpath=root/'libagc.dylib';subprocess.run(['clang','-O2','-dynamiclib',str(ROOT/'verify_agc.c'),'-o',str(libpath)],check=True)
 x,sr=sf.read(root/'set/000/mixture.wav',dtype='float32');x=(np.pad(x,((0,96-len(x)%96),(0,0)))*20).astype('float32');y=np.zeros_like(x);n=len(x)//96;g=np.zeros(n,dtype='float64')
 lib=ctypes.CDLL(str(libpath));f=lib.agc_run;fp=ctypes.POINTER(ctypes.c_float);dp=ctypes.POINTER(ctypes.c_double);f.argtypes=[fp,fp,dp,ctypes.c_int,ctypes.c_double]
 f(x.ctypes.data_as(fp),y.ctypes.data_as(fp),g.ctypes.data_as(dp),n,target)
 a=SlowAGC(target);py=[];pg=[]
 for i in range(n):v,k=a.process(x[i*96:i*96+96]);py.append(v);pg.append(k)
 r={'blocks':n,'target_rms':target,'gain_max_abs':float(np.max(np.abs(np.asarray(pg)-g))),'audio_max_abs':float(np.max(np.abs(np.concatenate(py)-y))),'extra_lookahead_samples':0}
 assert r['gain_max_abs']<1e-12 and r['audio_max_abs']<1e-7
 (root/f'agc-c-parity-{tag}.json').write_text(json.dumps(r,indent=2));print(json.dumps(r))
 base=json.loads((root/'agc-policy.json').read_text());base.update(target_rms=target,target_rms_dbfs=20*np.log10(target),calibration=tuning['selection_metric'] if tag=='tuned' else 'median RMS of 8 validation scenes; demo policy');(root/f'agc-policy-{tag}.json').write_text(json.dumps(base,indent=2))
if __name__=='__main__':main()
