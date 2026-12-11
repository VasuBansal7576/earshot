"""Block-join regression test for the offline endurance audit."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import soundfile as sf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qnx'))
from transitions import metrics

with TemporaryDirectory() as folder:
    pcm=Path(folder)/'edge.wav'
    x=np.zeros((8200,96,2),'f')
    x[8192:,:,1]=.3
    sf.write(pcm,x.reshape(-1,2),16000,subtype='FLOAT')
    lane=np.zeros(len(x),dtype='i')
    lane[8192:]=2
    danger=np.zeros_like(lane)
    danger[100:200]=1
    ticks=np.arange(len(x))
    ticks[4000:]+=1
    r=metrics(pcm,lane,danger,ticks)
    assert r['switch']['joins']==1 and r['RAW_to_BIG']['above_double']==1
    assert r['switch']['worst_absolute_seq']==8192 and r['switch']['absolute_p50_p99_max'][2]>.299
    assert r['across_hold']['joins']==1 and r['alarm_change']['joins']==2
    assert r['unchanged']['joins']==8195 and r['unchanged']['above_both_neighbors']==0
print('Boundary analysis passed for a right-channel step, two alert changes and a held tick.')
