"""Rebuild the target-only listening reference from the original LibriSpeech cuts.

The frozen generator writes the last dry utterance in column four. Only the
first three columns define the model, training data and SNR comparison. Never
use column four as the target in a multi-speaker listening score.
"""
import re
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
SPEECH=ROOT/'world/assets/librispeech/LibriSpeech/test-clean'


def source(cuts,n):
    clips=[]
    for name,offset in cuts:
        assert re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+',name) and isinstance(offset,int) and offset>=0
        speaker,book,_=name.split('-')
        y,rate=sf.read(SPEECH/speaker/book/(name+'.flac'),start=offset,frames=n)
        assert rate==16000 and y.ndim==1 and len(y)>0
        clips.append(y)
    x=np.concatenate(clips)[:n]
    assert len(x)==n and np.isfinite(x).all() and np.any(x)
    return x


def target(row,raw):
    parts=row['utterances']
    assert len(parts)==len(row['angles'])
    original=source(parts[0],len(raw))
    projected=raw[:,2].astype('d')
    scale=lambda x: np.sqrt(np.mean(x*x))
    norm=lambda x: x/scale(x)
    # Verify the recorded cuts and a physical link to the reverberant target.
    last=source(parts[-1],len(raw))
    assert np.allclose(norm(last),norm(raw[:,3].astype('d')),atol=2e-6,rtol=2e-6)
    x=norm(original)
    ref=norm(projected)
    corr=np.fft.irfft(np.fft.rfft(ref)*np.fft.rfft(x).conj())/len(ref)
    assert 0<=int(abs(corr).argmax())<160 and np.max(abs(corr))>.18,(row['seed'],np.max(abs(corr)),abs(corr).argmax())
    return np.repeat((x*scale(projected)).astype('<f4')[:,None],2,axis=1)


if __name__=='__main__':
    from challenge import load
    signals,meta=load()
    for row,raw in zip(meta['rows'],signals,strict=True):
        target(row,raw)
    print(len(signals),'target reference cuts verified against the simulated target')
