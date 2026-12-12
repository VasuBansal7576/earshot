"""Streaming reference for Earshot's optional spatial estimate.

Analyze the previous 128 frames on 32-frame boundaries. Synthesize only the
three most recent hops of each window, with an explicit dual window. This
returns frame n-64 in slot n, the contract of the QNX model input.
"""
import numpy as np
from scipy import fft, signal

N=128
HOP=32
DELAY=64
BINS=N//2+1
WIDTH=16
WIN=np.sin(np.pi*(np.arange(N)+.5)/N).astype(np.float32)
SYNTH=WIN.copy()
SYNTH[:HOP]=0
SYNTH/=np.tile((SYNTH.reshape(-1,HOP)**2).sum(0),4)


def transform(x):
    # [batch, samples, (left, right, optional target)]
    assert x.shape[1]%HOP==0
    a=np.pad(x,((0,0),(N-HOP,0),(0,0)))
    arr=np.lib.stride_tricks.sliding_window_view(a,N,axis=1)[:,::HOP]
    return fft.rfft(arr*WIN,axis=-1).transpose(0,1,3,2)


def synthesis(stft):
    n,t,_=stft.shape
    decoded=fft.irfft(stft,n=N,axis=-1)*SYNTH
    out=decoded[:,:,HOP:2*HOP].copy()
    out[:,1:]+=decoded[:,:-1,2*HOP:3*HOP]
    out[:,2:]+=decoded[:,:-2,3*HOP:]
    return out.reshape(n,t*HOP)


def features(spectra):
    left=spectra[...,0]
    right=spectra[...,1]
    mid=.5*(left+right)
    side=.5*(left-right)
    cross=2*mid*side.conj()
    m2=np.square(mid.real)+np.square(mid.imag)
    s2=np.square(side.real)+np.square(side.imag)
    power=m2+s2
    stats=np.stack([power,m2-s2,cross.real,cross.imag],axis=-1)
    def smooth(tau):
        a=np.float32(np.exp(-2./tau))
        return signal.lfilter(np.array([1-a],'f'),np.array([1,-a],'f'),stats,axis=1)
    quick=smooth(8)
    slow=smooth(52)
    features=np.empty((*mid.shape,WIDTH),dtype=np.float32)
    features[...,0]=np.linspace(-1,1,BINS)
    for k,r in enumerate((stats,quick,slow)):
        start=1+k*4
        p=r[...,0]
        features[...,start:start+3]=r[...,1:]/(1e-12+p[...,None])
        features[...,start+3]=np.clip(.2*np.log((1e-12+p)/(1e-12+p.mean(axis=-1,keepdims=True))),-2,2)
    features[...,13]=abs(features[...,2])
    features[...,14]=abs(features[...,3])
    features[...,15]=np.clip(.33*np.log((1e-12+power)/(1e-12+slow[...,0])),-2,2)
    return features,mid,side


def prepare(data):
    spectrum=transform(data[:,:,:3])
    x,m,s=features(spectrum)
    target=spectrum[...,2]
    # All complex terms share the same scale. Square-root weighting limits
    # the contribution of low frequencies without a large silent-bin loss.
    norm=(np.abs(m)**2+np.abs(s)**2+.0002)**.25
    terms=np.stack([m.real,m.imag,s.real,s.imag,target.real,target.imag],axis=-1)/norm[...,None]
    return x,terms


def combine(controls,m,s):
    a,b,c=np.moveaxis(controls,-1,0)
    return m*a+s*(b+1j*c)


if __name__=='__main__':
    x=np.random.default_rng(54).normal(size=(3,96*32,2)).astype('f')
    bins=transform(x)
    expected=np.pad(x[:,:-DELAY,0],((0,0),(DELAY,0)))
    assert np.max(abs(synthesis(bins[...,0])-expected))<1e-6
    print('Unity reconstruction has the required 64-frame delay.')
