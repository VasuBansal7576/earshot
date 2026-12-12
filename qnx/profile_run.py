"""Report output timing for one live acceptance recording, including held ticks."""
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
from source_trace import current

def profile(folder):
    rec=json.loads((folder/'acceptance.json').read_text())
    start,end=[rec['guest_'+x]['blocks'] for x in ['before','after']]
    ticks=[x for x in current([json.loads(row) for row in (folder/'trace.jsonl').read_text().splitlines()]) if start<x['id']<=end]
    assert [x['id'] for x in ticks]==list(range(start+1,end+1))
    audio=[x for x in ticks if not x['host_repeat']]
    assert [x['seq'] for x in audio]==list(range(rec['bridge']['received']))
    def dist(values):
        return {name:round(float(q),6) for name,q in zip(('median','p99','maximum'),np.percentile(values,[50,99,100]))}
    delta=np.diff([x['finish_ns'] for x in ticks])/1e6
    y,rate=sf.read(folder/'out.wav',always_2d=True)
    assert rate==16000 and y.shape==(96*len(audio),2) and np.isfinite(y).all()
    assert np.max(abs(y))<=10**(-6/20)
    digest=hashlib.sha256((folder/'out.wav').read_bytes()).hexdigest()
    return dict(blocks=len(audio),held=len(ticks)-len(audio),
                sequence_errors=rec['bridge']['seq_errors'],zero_blocks=int((np.max(abs(y.reshape(-1,192)),axis=1)==0).sum()),
                ladder=dict(zip(('RAW','SMALL','BIG'),np.bincount([x['ladder'] for x in audio],minlength=3).tolist())),
                request_to_ready_ms=rec.get('restart_ms'),kills=rec['kill_count'],pcm_sha256=digest,
                output_work_us=dist([(6-x['slack_ms'])*1000 for x in ticks]),
                finish_interval_ms=dist(delta),over_12ms=int((delta>12).sum()),
                round_trip_ms=rec['bridge']['host_round_trip_ms'],
                trace_sha256=hashlib.sha256((folder/'trace.jsonl').read_bytes()).hexdigest())

if __name__=='__main__':
    print(json.dumps(profile(Path(sys.argv[1])),indent=2))
