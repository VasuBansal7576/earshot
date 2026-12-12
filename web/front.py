"""Publish all 180 room/target pairs and the 36 paired QNX recordings.

FLAC previews use a reversible level change before 16-bit quantization. QNX
returns are float WAVs with the original samples, including the first block.
"""
import argparse
import io
import json
from pathlib import Path
import sys

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'direction'))
import challenge as c
from listen import folder,INDICES,SPEECH,FORWARD
sys.path.insert(0,str(ROOT/'tests'))
from direction_evidence import validate_challenge,validate_listening

SITE=ROOT/'site'
DEST=SITE/'audio/front'
INDEX=SITE/'listen/front-data.json'


def path_info(path):
    return dict(path=path.relative_to(SITE).as_posix(),sha256=c.digest_file(path))


def store(path,content,check):
    if check:
        if path.read_bytes()!=content:
            raise ValueError('Changed asset '+path.name)
    elif not path.exists() or path.read_bytes()!=content:
        path.write_bytes(content)
    return path_info(path)


def flac(path,x,scale,check):
    stream=io.BytesIO()
    expected=np.rint(x.astype('d')*scale*32768).astype('<i2')
    sf.write(stream,expected,16000,format='FLAC',subtype='PCM_16',compression_level=.65)
    stream.seek(0)
    y,rate=sf.read(stream,dtype='float32')
    assert rate==16000 and x.shape==y.shape
    restored=y.astype('d')/scale
    err=x.astype('d')-restored
    snr=float(10*np.log10((x.astype('d')**2).sum()/(err*err).sum()))
    assert np.max(abs(err))<.5001/32768/scale
    return dict(**store(path,stream.getvalue(),check),snr_db=round(snr,3))


def pack(check):
    data,meta=c.load()
    results=c.read(c.FIELD/'direction.json')
    rows=validate_challenge()
    hearing=validate_listening(rows)
    assert results['trials_sha256']==c.digest_file(c.FIELD/'direction_trials.jsonl')
    if not check:
        DEST.mkdir(parents=True,exist_ok=True)
    rooms=[]
    lengths=[]
    for i,(s,raw,r) in enumerate(zip(meta['rows'],data,rows,strict=True)):
        seed=str(s['seed'])
        assert r['data_sha256']==s['sha256'] and r['kind']==s['kind']
        scale=float(.95/float(abs(raw[:,:3]).max()))
        files={'room':flac(DEST/(seed+'-room.flac'),raw[:,:2],scale,check),
               'target':flac(DEST/(seed+'-target.flac'),raw[:,2],scale,check)}
        held={}
        if i in INDICES:
            for mode in [SPEECH,FORWARD]:
                d=folder(seed,'moderate',mode)
                m=c.read(d/'meta.json')
                assert m['input_sha256']==c.digest(raw[:,:2].tobytes())
                assert m['profile']=='moderate' and m['condition']==mode and m['frames']==96000
                assert m['voice_db']==0 and m['room_db']==-14 and m['delay']==174
                assert m['direction_sha256']==c.digest_file(c.FIELD/'direction.json')
                assert (not m['estimate_sha256'] if mode==SPEECH else m['estimate_sha256']==r['qnx_sha256'])
                path=d/'out.wav'
                y,rate=sf.read(path,dtype='float32')
                assert rate==16000 and y.shape==(96000,2) and c.digest(y.tobytes())==m['output_sha256']
                files[mode]=store(DEST/(seed+'-'+mode+'.wav'),path.read_bytes(),check)
                held[mode]=dict(holds=m['held_ticks'],warnings=m['warning'],backup=1000-m['candidate']['BIG'])
        rooms.append(dict(seed=s['seed'],kind=s['kind'],angles=[round(a,2) for a in s['angles']],
            gain=scale,source=s['utterances'][0],files=files,decisions=held,
            before=r['before'][:2],after=r['after'][:2]))
        lengths.extend(f['snr_db'] for f in files.values() if 'snr_db' in f)
    assert set(p.name for p in DEST.iterdir() if p.is_file() and not p.name.startswith('.'))=={
        Path(f['path']).name for r in rooms for f in r['files'].values()}
    mod=path_info(SITE/'listen/front.wasm')
    assert mod['sha256']==results['programs']['browser']
    study=dict(rooms=rooms,engine=mod,groups=results['groups'],timing=results['timing'],
        hearing=hearing,hearing_sha256=c.digest_file(c.FIELD/'direction_hearing.json'),
        source=c.digest_file(c.FIELD/'direction.json'),min_preview_snr_db=min(lengths),
        provenance='LibriSpeech test-clean, OpenSLR 12, CC BY 4.0. Vassil Panayotov, Guoguo Chen, Daniel Povey and Sanjeev Khudanpur. Simulated reflections using CIPIC head responses. See world/ASSETS.md for credits and the use notice.')
    store(INDEX,(json.dumps(study,separators=(',',':'),allow_nan=False)+'\n').encode(),check)
    print('180 rooms, 180 independent target previews, 36 QNX stereo returns. Worst preview SNR',min(lengths),'dB.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true')
    pack(p.parse_args().check)
