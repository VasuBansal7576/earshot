"""Send three AMI room excerpts through QNX. Publish the real returns and a headset comparison."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import struct

import numpy as np
import soundfile as sf

from hearing_trial import E, ROOT, WORLD, configure, ready, read, save, sha, trace, verify_build, pause_models
from guest_contract import stream
from low_delay import audio_network

D=ROOT/'bridge/out/meeting-field'
PUBLIC=ROOT/'site/listen/meeting'
BLOCKS=2000
N=BLOCKS*96
DELAY=64  # Normal profile. No NAL-R FIR.
SECONDS=12


def lufs(x):
    result=subprocess.run(['ffmpeg','-hide_banner','-nostats','-f','f32le','-ar','16000','-ac','2',
                           '-i','-','-af','ebur128','-f','null','-'],capture_output=True,
                          input=np.asarray(x,dtype='<f4').tobytes(),check=True)
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS',result.stderr.decode())[-1])


def source(item):
    name=item['scene']
    assert name in ('brief','finance','controls') and item['seconds']==SECONDS
    raw,rate=sf.read(WORLD/f'meeting/{name}-room.wav',dtype='float32')
    assert rate==16000 and raw.shape==(N,2) and sha(raw.astype('<f4').tobytes())==item['input_f32_sha256']
    # A fixed stereo microphone trim, shared by both inputs for the whole excerpt.
    trim=min(float(10**(-26/20)/np.sqrt(np.mean(raw**2))),float(.65/abs(raw).max()))
    return np.asarray(raw*trim,dtype='<f4'),trim


def record(item):
    name=item['scene']
    path=D/name
    if (path/'record.json').exists():
        return
    x,trim=source(item)
    path.mkdir(parents=True,exist_ok=False)
    sf.write(path/'trim.wav',x,16000,subtype='FLOAT')
    before=configure('normal','cafe')
    with (path/'run.log').open('w') as log:
        subprocess.run([sys.executable,ROOT/'bridge/earshot_world.py','--wav',path/'trim.wav',
                       '--seconds',str(SECONDS),'--in-flight','10','--no-play','--capture',path],timeout=30,check=True,stdout=log,stderr=log)
    after=ready()
    assert after['source_blocks']-before['source_blocks']==BLOCKS and after['source_sessions']==before['source_sessions']+1
    for key in ('ai_pid','small_pid','tracks','profile','preset','g_voice_db','g_rest_db','action_serial',
                'tx_drops','trace_lost','invalid_input','safety_missing'):
        assert after[key]==before[key], key
    records,series=trace(before,after,BLOCKS)
    peaks=np.max(abs(sf.read(path/'out.wav')[0].reshape(BLOCKS,-1)),axis=1)
    assert np.allclose(peaks,[x['peak'] for x in series],rtol=1e-5,atol=1e-8)
    assert all(row['safety_ready_ns']>0 for row in series)
    raw=''.join(json.dumps(row,separators=(',',':'))+'\n' for row in records).encode()
    (path/'trace.jsonl').write_bytes(raw)
    save(path/'record.json',dict(scene=name,trim=trim,build_sha256=sha((E/'build.json').read_bytes()),
         profile=before['profile'],preset=before['preset'],trace_sha256=sha(raw),guest_delacktime_ms=1,packet_window=10,
         room_gain_db=before['g_rest_db'],voice_gain_db=before['g_voice_db'],
         held=len(records)-BLOCKS,active_alerts=sum(bool(x['safety']) for x in series),
         lane=dict(zip(['RAW','SMALL','BIG'],np.bincount([x['ladder'] for x in series],minlength=3).tolist())),
         longest_interval_ms=float(np.diff([r['finish_ns'] for r in records]).max()/1e6)))


def export(item):
    name=item['scene']
    path=D/name
    recipe=read(path/'record.json')
    capture=read(path/'summary.json')
    assert capture['received']==capture['sent']==BLOCKS and not capture['mic'] and not capture['playback_enabled']
    assert not capture['seq_errors'] and not capture['error']
    assert recipe['trace_sha256']==sha((path/'trace.jsonl').read_bytes())
    assert recipe['build_sha256']==sha((E/'build.json').read_bytes())
    x,trim=source(item)
    assert recipe['trim']==trim and np.array_equal(x,sf.read(path/'in.wav',dtype='float32')[0])
    y,rate=sf.read(path/'out.wav',dtype='float32')
    close,rate2=sf.read(WORLD/f'meeting/{name}-close.wav',dtype='float32')
    assert rate==rate2==16000 and y.shape==x.shape==close.shape and np.max(abs(y))<=10**(-6/20)
    assert all(np.isfinite(t).all() for t in (x,y,close))
    # Keep unmodified files. Playback trims only the stream delay and applies
    # one constant per file. Headset timing is the corpus clock, not a target.
    signals=[x[:-DELAY],y[DELAY:],close[:-DELAY]]
    levels=[lufs(t) for t in signals]
    gains=[float(10**(-v/20)) for v in levels]
    target=min(10**(-23/20),.80/max(float(abs(t).max())*g for t,g in zip(signals,gains)))
    files={}
    for k,t,original,g,level in zip(('room','earshot','headset'),signals,(x,y,close),gains,levels):
        dest=PUBLIC/f'{name}-{k}.wav'
        # Use stable WAV headers. libsndfile's default PEAK chunk includes a timestamp.
        audio=original.astype('<f4').tobytes()
        header=struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',len(audio)+36,b'WAVE',b'fmt ',16,3,2,16000,128000,8,32,b'data',len(audio))
        dest.write_bytes(header+audio)
        assert np.array_equal(sf.read(dest,dtype='float32')[0],original)
        playback_gain=target*g
        files[k]=dict(path='listen/meeting/'+dest.name,sha256=sha(dest.read_bytes()),
                      peak=float(abs(original).max()),lufs=level,gain=playback_gain,playback_lufs=lufs(t*playback_gain))
    assert np.ptp([r['playback_lufs'] for r in files.values()])<.4
    print(name,recipe['lane'],levels,files['room']['playback_lufs'],flush=True)
    return dict(**recipe,files=files,silent=capture['silent_blocks'],offset_s=item['offset_s'],blocks=BLOCKS)


def main(render_only):
    assert not verify_build()
    inputs=read(E/'meeting_inputs.json')
    if not render_only:
        ready()
        try:
            impulse=np.zeros((16032,2),dtype=np.float32)
            impulse[8000]=.001
            with pause_models(configure('normal','cafe')):
                out=stream(impulse).reshape(-1,2)
            delay=(np.argmax(abs(out),axis=0)-8000).tolist()
            assert delay==[DELAY,DELAY],delay
            D.mkdir(exist_ok=True,parents=True)
            save(D/'alignment.json',dict(raw_delay_samples=delay,pcm_sha256=sha(out.tobytes())))
            for item in inputs['excerpts']:
                record(item)
        finally:
            configure('normal','cafe')
    PUBLIC.mkdir(exist_ok=True,parents=True)
    result=dict(source=inputs['source'],license=inputs['license'],credit=inputs['credit'],
                cuts=[export(item) for item in inputs['excerpts']],delay=DELAY,impulse=read(D/'alignment.json'),
                processing='Fixed stereo trim before QNX. No added noise. The headset mix never reaches QNX. Playback levels matched after the capture.')
    save(E/'meeting.json',result)
    (PUBLIC/'index.json').write_bytes((E/'meeting.json').read_bytes())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render-only',action='store_true')
    if parser.parse_args().render_only:
        main(True)
    else:
        with audio_network():
            main(False)
