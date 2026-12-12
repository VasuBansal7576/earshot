"""Publish original PCM with relative packet arrival times for the priority comparison."""
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT/'bridge/out/load-field'
EVIDENCE = ROOT/'docs/evidence/field'
TARGET = ROOT/'site/listen/pressure'


def load(row):
    folder = INPUT / row['name']
    out, rate = sf.read(folder/'out.wav', dtype='float32')
    raw = out.astype('<f4').tobytes()
    assert out.shape==(134400,2) and rate==16000 and np.isfinite(out).all()
    assert hashlib.sha256(raw).hexdigest()==row['output_hash']
    assert row['sequence_errors']==0 and row['received']==1400 and row['all_zero']==0
    stamps=[]
    with (folder/'timing.csv').open() as f:
        for i,r in enumerate(csv.DictReader(f)):
            assert int(r['seq'])==i
            ns=int(r['host_receive_ns'])
            assert abs((ns-int(r['host_send_ns']))/1e6-float(r['round_trip_ms']))<1e-6
            stamps.append(ns)
    assert len(stamps)==1400 and np.all(np.diff(stamps)>=0)
    relative=[t-stamps[0] for t in stamps]
    simulated = []
    next_sample=0
    for i,ns in enumerate(relative):
        available=max(0,(ns*16000 + 999999999)//1000000000 - 512)
        if available>next_sample:
            simulated.append((available-next_sample,i,next_sample))
        next_sample=max(next_sample,available)+96
    frames,seq,at=max(simulated,default=(0,None,None))
    return raw,dict(**row,arrivals_ns=relative,
        largest_return_interval_ms=np.diff(relative).max().item()/1e6,
        initial_32ms=dict(largest_gap_frames=frames,at_frame=at,waiting_for_seq=seq,
                          delay_frames=next_sample-134400))


def build():
    rows=json.loads((EVIDENCE/'load.json').read_text())
    TARGET.mkdir(parents=True,exist_ok=True)
    outputs,manifest={},[]
    source=None
    for r in rows:
        name=r['name']
        assert name in ['quiet','replay','low','contended','high','inverted']
        # Float WAV containers include a write timestamp. Hash the transport samples.
        x,rate=sf.read(INPUT/name/'in.wav',dtype='float32')
        assert x.shape==(134400,2) and rate==16000 and np.isfinite(x).all()
        current=hashlib.sha256(x.astype('<f4').tobytes()).hexdigest()
        if source is None:
            source=current
        assert source==current
        raw,item=load(r)
        outputs[name]=raw
        if name in ['quiet','contended','high','inverted']:
            (TARGET/(name+'.pcm')).write_bytes(raw)
            manifest.append(item)
            print(name,item['initial_32ms'])
    assert len(outputs)==6
    data=dict(source='scene_0002_kitchen',input_pcm_sha256=source,rate=16000,frames_per_block=96,
              repeat_equal=outputs['quiet']==outputs['replay'],runs=manifest)
    (TARGET/'index.json').write_text(json.dumps(data,allow_nan=False,separators=(',',':'))+'\n')


if __name__=='__main__':
    build()
