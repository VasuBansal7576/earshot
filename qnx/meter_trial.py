"""Read the live 20-channel meters over the same QNX WebSocket used by the phone.

Uses generated mixtures, four in-flight audio blocks, no audio devices and no
screen automation. Polls that see a fallback without the full bank predict no
labels. Never retry a window to get a more convenient set of labels.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import subprocess
import time

import numpy as np
import soundfile as sf

from acceptance import ROOT, SSH, stats
from build_record import check
from guest_contract import stream
from low_delay import audio_network
from socket_client import ws_connect, ws_recv_json

E = ROOT/'docs/evidence/field'
D = ROOT/'bridge/out/meter-field'
BLOCKS = 833
# Wait half a second then use the first phone update at or after each mark.
MARKS = [83 + 117*i for i in range(7)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text())


def configure(mode):
    assert mode in ('off','on') and SSH[2]=='2222'
    script=f'echo normal >/dev/earshot/fit && echo cafe >/dev/earshot/preset && echo {mode} >/dev/earshot/tracks'
    subprocess.run(SSH+[script],check=True,timeout=20)
    current=stats()
    assert current['engine']=='onnxruntime' and bool(current['tracks'])==(mode=='on') and not current['streaming']


def capture(source, pool):
    seed=source['seed']
    pcm,rate=sf.read(ROOT/f'models/out/meter/{seed}.wav',dtype='float32',always_2d=True)
    assert rate==16000 and pcm.shape==(BLOCKS*96,2) and sha(pcm.tobytes())==source['sha256']
    before=stats()
    assert not before['streaming'] and before['tracks'] and before['high_res_timer']
    polls=[]
    with ws_connect('127.0.0.1',7001) as ws:
        task=pool.submit(stream,pcm)
        while not task.done():
            row=ws_recv_json(ws)
            if row.get('t')!='stats' or not row['streaming']:
                continue
            pos=row['source_blocks']-before['source_blocks']
            assert row['tracks'] and 0<=pos<=BLOCKS
            full=bool(row['tracks_active'] and row['meter_mask']==(1<<20)-1)
            levels=row['meter']
            assert len(levels)==20 and np.isfinite(levels).all()
            polls.append(dict(block=pos,full=full,db=levels))
        result=task.result()
    after=stats()
    assert after['source_blocks']-before['source_blocks']==len(result)==BLOCKS
    assert after['source_sessions']==before['source_sessions']+1
    assert all(after[k]==before[k] for k in ('trace_lost','safety_missing','tx_drops','invalid_input'))
    indexed=[]
    for mark in MARKS:
        # A delayed stats frame is a missing estimate, not a perfect observation.
        item=next((x for x in polls if mark<=x['block']<min(mark+42,BLOCKS+1)),None)
        indexed.append(item)
    details=dict(seed=seed,input_sha256=source['sha256'],output_sha256=sha(result.astype('<f4').tobytes()),
                 build_sha256=sha((E/'build.json').read_bytes()),frames=len(result)*96,
                 guest_delacktime_ms=1,ticks=after['blocks']-before['blocks'],polls=len(polls),
                 full_polls=sum(x['full'] for x in polls),observations=indexed)
    folder=D/str(seed)
    folder.mkdir(exist_ok=True)
    sf.write(folder/'out.wav',result.reshape(-1,2),16000,subtype='FLOAT')
    (folder/'all.json').write_text(json.dumps(polls)+'\n')
    temp=folder/'progress.json'
    temp.write_text(json.dumps(details,allow_nan=False)+'\n')
    os.replace(temp,folder/'complete.json')
    return details


def verify(source):
    folder=D/str(source['seed'])
    row=read(folder/'complete.json')
    audio,rate=sf.read(folder/'out.wav',dtype='float32')
    assert rate==16000 and audio.shape==(BLOCKS*96,2) and sha(audio.tobytes())==row['output_sha256']
    assert row['input_sha256']==source['sha256'] and row['build_sha256']==sha((E/'build.json').read_bytes())
    return row


def run(limit,challenge=False):
    assert not check() and not stats()['streaming']
    D.mkdir(exist_ok=True,parents=True)
    key='shortcut' if challenge else 'meter'
    sources=read(E/(key+'_inputs.json'))['scenes']
    size=100 if challenge else 200
    if limit is None:
        limit=size
    assert len(sources)==size and 1<=limit<=size
    try:
        configure('on')
        records=[]
        with ThreadPoolExecutor(max_workers=1) as pool:
            for i,source in enumerate(sources[:limit]):
                if not (D/str(source['seed'])/'complete.json').is_file():
                    capture(source,pool)
                row=verify(source)
                records.append(row)
                print(i+1,source['seed'],row['full_polls'],row['polls'],flush=True)
        if limit==size:
            (E/(key+'_frames.jsonl')).write_text(''.join(
                json.dumps(row,separators=(',',':'),allow_nan=False)+'\n' for row in records))
    finally:
        configure('off')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--challenge',action='store_true')
    args=parser.parse_args()
    with audio_network():
        run(args.limit,args.challenge)
