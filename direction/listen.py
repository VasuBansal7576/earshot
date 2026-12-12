"""Send unchanged stereo and optional precomputed QNX spatial estimates through Earshot.

The guest audio graph owns the deadline, independent alert monitor, compression
and digital limiter. The spatial estimate is admitted only on a timely BIG
decision. Reuse the first run of each case. Never retry a late block.
"""
import json
from pathlib import Path
import sys
import time

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/name) for name in ('direction','qnx','bridge')]
import challenge as c
import hearing_trial as h
from guest import helper, infer
from reference import target
from clips import render
from low_delay import audio_network

D=c.OUT/'listening'
E=c.FIELD
FORWARD='forward'
SPEECH='speech'
INDICES=[i for i in range(36) if i%6<3]


def jobs():
    for j,index in enumerate(INDICES):
        pair=[SPEECH,FORWARD]
        for mode in (pair if j%2==0 else pair[::-1]):
            yield str(771043+index),'moderate',mode
    for demo in h.DEMOS:
        for profile in h.PROFILES:
            yield demo,profile,FORWARD


def folder(scene,profile,mode):
    return D/scene/(profile+'-'+mode)


def prepare(demo,program):
    dest=D/demo
    dest.mkdir(exist_ok=True,parents=True)
    estimate=dest/'guest.npz'
    x=original(demo)
    identity=c.digest_file(c.BIN)
    if not estimate.exists():
        y,t=infer(program,x,True)
        np.savez(estimate,source=h.sha(x),program=identity,qnx=y,durations=t)
    with np.load(estimate,allow_pickle=False) as f:
        assert f['source']==h.sha(x) and f['program']==identity and len(f['durations'])==5000


def original(demo):
    assert demo in h.DEMOS
    x,sr=sf.read(h.WORLD/demo/'mix_binaural.wav',dtype='float32')
    assert sr==16000 and x.shape==(480000,2)
    return x


def inputs(scene,data,meta):
    if scene in h.DEMOS:
        x=original(scene)
        path=D/scene/'guest.npz'
        dry,sr=sf.read(h.WORLD/scene/'stems/target_speech_dry.wav',dtype='float32')
        assert sr==16000
        identity=h.sha(x)
    else:
        index=int(scene)-771043
        assert index in INDICES
        raw=data[index]
        row=meta['rows'][index]
        x=np.ascontiguousarray(raw[:,:2])
        path=c.DEST/(scene+'.npz')
        dry=target(row,raw)
        identity=row['sha256']
    with np.load(path,allow_pickle=False) as f:
        assert f['source']==identity and f['program']==c.read(E/'direction.json')['programs']['qnx']
        y=f['qnx']
    assert x.shape==dry.shape==(len(y),2) and len(y)%96==0 and not np.any(y[:64])
    assert x.dtype==dry.dtype==y.dtype=='<f4' and all(np.isfinite(a).all() for a in (x,y,dry))
    assert np.max(abs(y))<=1 and np.max(abs(x))<=1
    return x,dry,y


def capture(scene,profile,mode,samples):
    directory=folder(scene,profile,mode)
    x,dry,y=samples
    forward=mode==FORWARD
    n=len(x)//96
    expected=dict(scene=scene,profile=profile,condition=mode,
        voice_db=0,room_db=-14,sr=16000,frames=len(x),delay=h.LATENCY,
        input_sha256=h.sha(x),reference_sha256=h.sha(dry),estimate_sha256=h.sha(y) if forward else None,
        build_sha256=c.digest_file(E/'build.json'),direction_sha256=c.digest_file(E/'direction.json'))
    if (directory/'meta.json').exists():
        saved=c.read(directory/'meta.json')
        assert all(saved[k]==v for k,v in expected.items())
        out,sr=sf.read(directory/'out.wav',dtype='float32')
        assert out.shape==x.shape and sr==16000 and h.sha(out)==saved['output_sha256']
        assert c.digest_file(directory/'trace.jsonl')==saved['trace_sha256']
        return saved
    h.configure(profile,'cafe')
    h.guest('echo "speech=0 rest=-14" >/dev/earshot/mix')
    before=h.ready()
    assert before['profile']==h.profile_name(profile) and before['preset']=='custom'
    assert before['g_voice_db']==0 and before['g_rest_db']==-14 and not before['tracks']
    directory.mkdir(parents=True,exist_ok=False)
    output,zeros=render(x.tobytes(),y.tobytes() if forward else None)
    out=np.frombuffer(output,'<f4').reshape(x.shape)
    sf.write(directory/'out.wav',out,16000,subtype='FLOAT')
    time.sleep(.09)
    after=h.ready()
    assert after['source_blocks']==before['source_blocks']+n and after['source_sessions']==before['source_sessions']+1
    for key in ('ai_pid','small_pid','profile','tracks','preset','g_voice_db','g_rest_db',
                'action_serial','trace_lost','tx_drops','invalid_input'):
        assert before[key]==after[key],key
    rows,series=h.trace(before,after,n)
    trace=directory/'trace.jsonl'
    trace.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
    peak=np.max(abs(out.reshape(n,-1)),axis=1)
    assert np.allclose(peak,[r['peak'] for r in series],rtol=1e-5,atol=1e-8)
    assert max(peak)<=10**(-6/20)+1e-7 and zeros==int(np.sum(peak==0))
    count=np.bincount([r['ai_candidate'] for r in series],minlength=3)
    assert count[2]>0 and sum(count)==n
    meta=dict(expected,output_sha256=h.sha(output),trace_sha256=c.digest_file(trace),
        config=h.profile_name(profile),session=series[0]['session'],
        candidate=dict(zip(['RAW','SMALL','BIG'],count.tolist())),peak=float(max(peak)),
        held_ticks=len(rows)-n,midstream_holds=sum(r['host_repeat'] and r['seq']<n-1 for r in rows),
        intervals_over_12ms=int(np.sum(np.diff([r['finish_ns'] for r in rows])>12000000)),
        warning=sum(0<r['safety']<6 for r in series),missing=sum(r['safety']==6 for r in series),
        silent=zeros)
    h.save(directory/'meta.json',meta)
    return meta


def run():
    assert not h.verify_build() and c.read(E/'direction.json')['programs']['qnx']==c.digest_file(c.BIN)
    x,data=c.load()
    records=[]
    with audio_network():
        h.ready()
        try:
            with helper() as program:
                for demo in h.DEMOS:
                    prepare(demo,program)
                    print('Ready',demo,flush=True)
            for j,(scene,profile,mode) in enumerate(jobs()):
                print(j+1,scene,profile,mode,flush=True)
                rec=capture(scene,profile,mode,inputs(scene,x,data))
                records.append(rec)
                print(rec['candidate'],'held',rec['held_ticks'],'warning',rec['warning'],'missing',rec['missing'],flush=True)
        finally:
            h.configure('normal','cafe')
    assert len(records)==54
    h.save(E/'direction_captures.json',dict(
        conditions='First six seeds per competing group, interleaved order. Additional six demo recordings per profile.',
        scope='File input. A confined QNX helper prepares the spatial estimate before streaming. Only a BIG decision admits it. The original room reaches both AI workers and the monitor.',
        alignment='One interval for all conditions. First 174 frames of QNX output and last 174 input frames excluded. No retries for held ticks.',
        records=records))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Measurements require assertions enabled')
    run()
