"""Measure the delay between a direct acoustic marker and its returned copy.
A phone recording must contain both signals. No microphone is opened here.
"""
import argparse,json
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import chirp, correlate, find_peaks, resample_poly, windows

RATE=16000
def probe():
    t=np.arange(288)/RATE
    return (chirp(t,550,t[-1],3900)*windows.tukey(len(t),.4)*.045).astype('float32')
def analyze(x):
    ref=probe().astype('float64'); x=np.asarray(x,dtype='float64')
    corr=abs(correlate(x,ref,mode='valid',method='fft'))
    energy=np.maximum(0,correlate(x*x,np.ones(len(ref)),mode='valid',method='fft'))
    conf=corr/np.sqrt(np.maximum(energy,1e-12)*np.sum(ref**2))
    peaks=find_peaks(conf,distance=round(.018*RATE),height=.30)[0]
    peaks=peaks[corr[peaks]>.04*corr.max()]
    times=[];i=0
    while i<len(peaks):
        batch=peaks[i:][peaks[i:]-peaks[i]<.65*RATE]
        i+=len(batch)
        if len(batch)==2:times.append(round((batch[1]-batch[0])*1000/RATE,3))
    if len(times)<3:raise ValueError('Need at least three unambiguous direct/return pairs')
    median=np.median(times)
    if np.median(abs(np.array(times)-median))>15:raise ValueError('Unstable loop or unrelated echoes')
    return {'delays_ms':times,'median_ms':float(median),'pairs':len(times)}
def read(p):
    a,sr=sf.read(p,always_2d=True)
    return analyze(resample_poly(a.mean(axis=1),RATE,sr))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--markers',type=Path,help='Write a low-level test file. Does not play audio.')
    p.add_argument('--speaker',type=Path);p.add_argument('--earbud',type=Path)
    p.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    x=np.zeros(12*RATE)
    for i in range(1,12,2):x[i*RATE:i*RATE+288]=probe()
    if a.markers:sf.write(a.markers,x,RATE)
    if a.self_test:
        for delay in [512,3568]:
            z=x+.3*np.roll(x,delay)+np.random.default_rng(11).normal(0,.0002,len(x))
            assert analyze(z)['median_ms']==delay/16
        try:analyze(x)
        except ValueError:pass
        else:raise AssertionError('Missing return cannot be scored')
        print('Synthetic timing tests passed. No physical measurement.')
    results={k:read(f) for k,f in [('speaker',a.speaker),('earbud',a.earbud)] if f}
    if len(results)==2:results['route_delta_ms']=results['earbud']['median_ms']-results['speaker']['median_ms']
    if results:print(json.dumps(results,indent=2))
