"""Record the prespecified 30 short and six long listening scenes on the development VM.

The fitted control uses the *same* QNX graph with both model processes stopped.
The independent warning monitor, fitting and limiter stay active. Each source
connection resets session state. No physical microphone or speaker is opened.
"""
import argparse
import hashlib
import json
import os
from contextlib import contextmanager
import signal
import subprocess
import sys
import time

import numpy as np
import soundfile as sf

from acceptance import ROOT, SSH, stats
from build_record import check as verify_build
from source_trace import current
from low_delay import audio_network
from dev_ports import DEV

D = ROOT/'bridge/out/field-hearing'
E = ROOT/'docs/evidence/field'
WORLD = ROOT/'world/out'
PROFILES = ('mild','moderate','sloping_hf')
DEMOS = ('cafe','street','kitchen','park','home_alone','talk_with_friend')
PRESETS = {'street':'street','home_alone':'home'}
LATENCY = 174


def read(path):
    return json.loads(path.read_text())


def save(path,data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,allow_nan=False,indent=2)+'\n')
    os.replace(tmp,path)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def short_set():
    scenes=[s['scene_id'] for s in read(WORLD/'eval/index.json')[:30]]
    assert len(scenes)==30 and all(s==f'scene_{i:04d}_{DEMOS[i%6]}' for i,s in enumerate(scenes))
    return scenes


def jobs():
    for profile in PROFILES:
        yield '_calibration',profile,False
    for scene in short_set():
        yield scene,'moderate',False
    for scene in DEMOS:
        for profile in PROFILES:
            yield scene,profile,True
    for scene in short_set():
        yield scene,'moderate',True


def empathy_jobs():
    # The long phone comparison uses only the six moderate, assisted scenes.
    yield '_calibration', 'moderate', False
    for scene in DEMOS:
        yield scene, 'moderate', True


def recorded_empathy():
    for task in empathy_jobs():
        if not (paths(*task)[0] / 'meta.json').is_file() or validate(*task)['midstream_repeats']:
            return False
    return True


def ready():
    x=stats()
    assert SSH[2]==str(DEV.ssh) and not x['streaming'] and x['engine']=='onnxruntime'
    assert x['pipeline']==x['safety_engine']=='core_real' and x['high_res_timer']
    assert x['ai_pid']==x['ai_ready_pid']>1 and x['small_pid']==x['small_ready_pid']>1
    return x


def guest(command):
    return subprocess.check_output(SSH+[command],timeout=24)


def profile_name(profile):
    return 'sloping' if profile=='sloping_hf' else profile


def configure(profile,preset):
    if profile not in (*PROFILES,'normal') or preset not in ('cafe','street','home'):
        raise ValueError('Unexpected test settings')
    name=profile_name(profile)
    guest(f'echo off >/dev/earshot/tracks && echo {preset} >/dev/earshot/preset && echo {name} >/dev/earshot/fit')
    state=ready()
    assert state['profile']==name and state['preset']==preset and not state['tracks']
    return state


@contextmanager
def pause_models(before):
    """Pin both PIDs and executable names. EOF, a timeout or a failed test resumes both."""
    big,small=int(before['ai_pid']),int(before['small_pid'])
    assert big>1 and small>1 and big!=small and SSH[2]==str(DEV.ssh)
    cmd = f"""big={big}
small={small}
test "$(cat /proc/$big/exefile)" = /data/earshot/earshot-ai-big || exit 2
test "$(cat /proc/$small/exefile)" = /data/earshot/earshot-ai-small || exit 3
restore() {{
    if test "$(cat /proc/$big/exefile)" = /data/earshot/earshot-ai-big; then kill -CONT "$big"; fi
    if test "$(cat /proc/$small/exefile)" = /data/earshot/earshot-ai-small; then kill -CONT "$small"; fi
}}
trap 'restore' EXIT
trap 'exit 5' HUP INT TERM
kill -STOP "$big" "$small" || exit 4
echo PAUSED
read done || exit 0
"""
    proc=subprocess.Popen(SSH+[cmd],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        if proc.stdout.readline().strip()!='PAUSED':
            raise RuntimeError('Could not confirm both worker identities')
        yield
    finally:
        proc.stdin.close()
        if proc.wait(timeout=8):
            raise RuntimeError('Cannot verify worker restoration')
        after=ready()
        assert after['ai_pid']==big and after['small_pid']==small


def paths(scene,profile,ai):
    folder=D/scene/(('ai_' if ai else 'raw_')+profile)
    if scene=='_calibration':
        source=D/scene/'impulse.wav'
    elif scene in DEMOS:
        source=WORLD/scene/'mix_binaural.wav'
    else:
        source=WORLD/'eval'/scene/'mix_binaural.wav'
    return folder,source


def trace(before,after,n):
    count=after['blocks']-before['blocks']
    assert n<=count<2*n
    cmd=('cd /data/earshot && { if test -s trace.jsonl.previous; then tail -n '+str(count)+
         ' trace.jsonl.previous; fi; tail -n '+str(count)+' trace.jsonl; }')
    for delay in (.12,.25,.5):
        time.sleep(delay)
        rows=current([json.loads(line) for line in guest(cmd).splitlines()])
        if rows and rows[-1]['id']==after['blocks'] and len(rows)>=count:
            break
    rows=rows[-count:]
    if [r['id'] for r in rows]!=list(range(before['blocks']+1,after['blocks']+1)):
        raise RuntimeError('Missing output trace')
    source=[b for b in rows if not b['host_repeat']]
    if [r['seq'] for r in source]!=list(range(n)) or len({r['session'] for r in source})!=1:
        raise RuntimeError('Incomplete or mixed source sequence')
    return rows,source


def capture(scene,profile,ai,window=4):
    folder,source=paths(scene,profile,ai)
    condition=folder.name
    if (folder/'meta.json').exists():
        return validate(scene,profile,ai,window)
    if folder.exists():
        raise RuntimeError(f'Incomplete trial retained. Inspect before retrying {folder}')
    n={'_calibration':334}.get(scene,5000 if scene in DEMOS else 1000)
    original,rate=sf.read(source,dtype='float32')
    assert rate==16000 and original.shape==(n*96,2) and np.isfinite(original).all()
    preset=PRESETS.get(scene,'cafe')
    before=configure(profile,preset)
    folder.mkdir(parents=True,exist_ok=False)
    print('Recording',scene,condition,flush=True)
    cmd=[sys.executable,ROOT/'bridge/earshot_world.py','--wav',source,'--seconds',str(len(original)/rate),
         '--capture',folder,'--no-play','--in-flight',str(window)]
    with (folder/'bridge.log').open('w') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=n*.006+25,check=True)
    after=ready()
    assert after['source_blocks']-before['source_blocks']==n and after['source_sessions']==before['source_sessions']+1
    for name in ('ai_pid','small_pid','tracks','profile','preset','g_voice_db','g_rest_db',
                 'action_serial','trace_lost','invalid_input','tx_drops'):
        assert after[name]==before[name],name
    records,series=trace(before,after,n)
    data=''.join(json.dumps(r,separators=(',',':'))+'\n' for r in records).encode()
    (folder/'trace.jsonl').write_bytes(data)
    sm=read(folder/'summary.json')
    assert sm['packet_window']==window and not sm['mic']
    assert sm['received']==n and not (sm['seq_errors'] or sm['error'] or sm['playback_enabled'])
    x,sr=sf.read(folder/'in.wav',dtype='float32')
    y,sy=sf.read(folder/'out.wav',dtype='float32')
    assert sr==sy==16000 and x.shape==y.shape and np.array_equal(x,original)
    peaks=np.max(np.abs(y.reshape(n,-1)),axis=1)
    assert np.isfinite(y).all() and peaks.max()<=10**(-6/20)
    assert np.allclose(peaks,[r['peak'] for r in series],rtol=1e-5,atol=1e-8)
    counts=np.bincount([r['ladder'] for r in series],minlength=3)
    assert sum(counts)==n and (counts[2]>0 if ai else counts[0]==n)
    codes=[r['safety'] for r in series]
    near=(np.max(np.abs(x.reshape(n,-1)),axis=1)>.001)&(peaks<1e-5)
    calibration=scene=='_calibration'
    if calibration:
        delays=(np.argmax(abs(y),axis=0)-np.argmax(abs(x),axis=0)).tolist()
        assert delays==[LATENCY,LATENCY],delays
    else:
        delays=read(paths('_calibration',profile,False)[0]/'meta.json')['latency_samples_per_ear']
    item=dict(scene=scene,profile=profile,condition=condition,preset=preset,
              packet_window=window,
              midstream_repeats=sum(bool(r['host_repeat']) and r['seq']<n-1 for r in records),
              ai_enabled=ai,effective_fit=before['profile'],voice_gain_db=before['g_voice_db'],
              room_gain_db=before['g_rest_db'],input_frames=len(x),output_frames=len(y),rate=rate,
              input_exact=True,latency_samples_per_ear=delays,latency_samples=delays[0],
              peak=float(peaks.max()),silent_blocks=int(np.count_nonzero(peaks==0)),
              quiet_after_startup=int(np.sum(near[2:])),sequence_errors=sm['seq_errors'],
              trace_records=len(records),repeats=len(records)-n,
              ladder=dict(zip(['RAW','SMALL','BIG'],counts.tolist())),
              warning_blocks=sum(0<c<6 for c in codes),missing_monitor=sum(c==6 for c in codes),
              trace_sha256=sha(data),input_pcm_sha256=sha(x),output_pcm_sha256=sha(y),
              build_sha256=sha((E/'build.json').read_bytes()))
    if not calibration:
        item['dry_sha256']=sha((source.parent/'stems/target_speech_dry.wav').read_bytes())
    save(folder/'meta.json',item)
    print(condition,'main',int(counts[2]),'held',item['repeats'],'warning',item['warning_blocks'],flush=True)
    return item


def aligned_trial(scene,profile,ai,window=4):
    """Repeat only for a held source inside the input. Retain every excluded trial."""
    folder=paths(scene,profile,ai)[0]
    prior=D/'alignment-retries'/scene/folder.name
    previous=sorted(prior.glob('*/meta.json'))
    assert all(read(p).get('packet_window',4)==window and read(p)['midstream_repeats']>0 for p in previous)
    if len(previous)==2 and (folder/'meta.json').is_file() and read(folder/'meta.json')['midstream_repeats']:
        raise RuntimeError(f'{folder} exhausted all three aligned recording attempts.')
    for attempt in range(len(previous),3):
        item=capture(scene,profile,ai,window)
        if not item['midstream_repeats']:
            return item
        if attempt==2:
            raise RuntimeError(f'{folder} still has a held input. All three recordings retained.')
        print('A held input changes source alignment. Retaining trial',attempt+1,flush=True)
        prior.mkdir(parents=True,exist_ok=True)
        folder.rename(prior/str(attempt+1))
    raise RuntimeError('Unexpected retry count')


def capture_window(captures):
    """The original records predate the field and always used four packets."""
    window=captures.get('packet_window',4)
    assert type(window) is int and window in (4,10)
    for row in captures['records']+captures['excluded']:
        assert type(row.get('packet_window',4)) is int and row.get('packet_window',4)==window
    return window


def validate_set(captures):
    """Re-read all sources, audio and guest logs with the recorded transport."""
    window=capture_window(captures)
    records=captures['records']
    assert len(records)==81 and [validate(*job,window=window) for job in jobs()]==records
    assert all(row['midstream_repeats']==0 for row in records)
    assert all(row['midstream_repeats']>0 for row in captures['excluded'])


def validate(scene,profile,ai,window=None):
    if window is None:
        manifest=E/'profile_captures.json'
        window=capture_window(read(manifest)) if manifest.is_file() else 4
    assert type(window) is int and window in (4,10)
    folder,source=paths(scene,profile,ai)
    item=read(folder/'meta.json')
    for actual in (item,read(folder/'summary.json')):
        assert type(actual.get('packet_window',4)) is int and actual.get('packet_window',4)==window
    assert item['scene']==scene and item['profile']==profile and item['ai_enabled']==ai
    assert item['build_sha256']==sha((E/'build.json').read_bytes())
    assert item['trace_sha256']==sha((folder/'trace.jsonl').read_bytes())
    for path,key in [(source,'input'),(folder/'in.wav','input'),(folder/'out.wav','output')]:
        x,rate=sf.read(path,dtype='float32')
        assert rate==16000 and item[key+'_pcm_sha256']==sha(x)
    if scene!='_calibration':
        assert item['dry_sha256']==sha((source.parent/'stems/target_speech_dry.wav').read_bytes())
    return item


def main(only,window=4):
    assert not verify_build()
    ready()
    D.mkdir(parents=True,exist_ok=True)
    source=paths('_calibration','moderate',False)[1]
    source.parent.mkdir(exist_ok=True)
    impulse=np.zeros((32064,2),dtype=np.float32)
    impulse[8000,:]=.001
    if not source.exists():
        sf.write(source,impulse,16000,subtype='FLOAT')
    assert np.array_equal(sf.read(source,dtype='float32')[0],impulse)
    # A termination signal must unwind the guard holding our SSH pipe open.
    def terminate(*_):
        raise SystemExit('Capture stopped')
    signal.signal(signal.SIGTERM,terminate)
    try:
        for scene,profile,ai in (empathy_jobs() if only=='empathy' else jobs()):
            if only and only!='empathy' and only!=('calibration' if scene=='_calibration' else 'demo' if scene in DEMOS else 'short'):
                continue
            meta=paths(scene,profile,False)[0]/'meta.json'
            if ai or (meta.exists() and not read(meta)['midstream_repeats']):
                aligned_trial(scene,profile,ai,window)
            else:
                with pause_models(ready()):
                    aligned_trial(scene,profile,ai,window)
        if only:
            return
        rows=[validate(*job,window=window) for job in jobs()]
        assert len(rows)==81
        save(E/'profile_captures.json',dict(
            method='Exact 16 kHz QNX PCM. Same fit, preset and input. RAW control pauses both workers. Warning override stays active.',
            guest_delacktime_ms=1,packet_window=window,
            delay='Peak of a stereo impulse through fitted RAW, applied to both model and RAW paths. Warning bypass has lower delay.',
            retry_policy='Allow two retries only for held input before the final source block. Never select by score.',
            excluded=[read(f) for f in sorted((D/'alignment-retries').glob('*/*/*/meta.json'))],
            physical_playback=False,records=rows))
        print('Verified 3 calibrations and 78 captures.')
    finally:
        configure('normal','cafe')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packets',type=int,choices=(4,10),default=4,
                        help='Read-ahead for these prerecorded inputs only.')
    parser.add_argument('--only',choices=['calibration','demo','short','empathy'])
    args=parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    if args.only=='empathy' and args.packets==4 and recorded_empathy():
        print('Validated the six 30-second recordings and calibration. No guest contacted.')
    else:
        with audio_network():
            main(args.only,args.packets)
