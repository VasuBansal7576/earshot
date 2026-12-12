"""Record the guest and real phone. Use only on the prepared, idle development VM."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
import soundfile as sf

from script import ROOT, SOURCE
sys.path.insert(0, str(ROOT / "qnx"))
from acceptance import stats
from fader_trial import prepared, configure
from hearing_trial import configure as profile, guest, ready, trace
from low_delay import audio_network


def read(path):
    return json.loads(path.read_text())


def save(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def terminal():
    commands=[
        'uname -a',
        "pidin sched | grep -E 'pid tid|earshot-(safety|out|io|ai)'",
        'ls /dev/earshot',
        'pidin -p earshot-ai-big -f a_',
        'cd /data/earshot/logs && grep "denial output shm" earshot-supervisor.log | tail -1',
        'cd /data/earshot/logs && grep "socket probe" earshot-supervisor.log | tail -1',
    ]
    parts=[]
    for command in commands:
        start=time.monotonic()
        out=guest(command).decode()
        parts.append(dict(command=command,response=out,elapsed=time.monotonic()-start))
    assert 'QNX' in parts[0]['response'] and '8.0' in parts[0]['response']
    table=parts[1]['response']
    for term in ('earshot-safety','earshot-out','earshot-ai','62f','63f','20f'):
        assert term in table,(term,table)
    assert 'mix' in parts[2]['response'] and 'stats' in parts[2]['response']
    assert 'earshot_ai_t' in parts[3]['response']
    assert 'errno=13' in parts[4]['response'] and 'errno=1 ' in parts[5]['response']
    return parts


def record():
    d=SOURCE/('guest-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ'))
    d.mkdir(exist_ok=False,parents=True)
    print('Writing',d,flush=True)
    app=prepared()
    save(d/'build.json',app)
    seconds=39
    n=seconds*1000//6
    with audio_network():
        try:
            before=configure('raw')
            with (d/'bridge.log').open('w') as log:
                proc=subprocess.Popen([sys.executable,'bridge/earshot_world.py','--scene','kitchen','--seconds',
                        str(seconds),'--in-flight','10','--no-play','--capture',d],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                try:
                    for i in range(100):
                        if stats()['streaming']:
                            break
                        if proc.poll() is not None:
                            raise ValueError('Bridge failed')
                        time.sleep(.05)
                    else:
                        raise TimeoutError('No live stream')
                    phone=subprocess.Popen(['node','video/entry/take.cjs',d],cwd=ROOT)
                    try:
                        time.sleep(3)
                        save(d/'shell.json',terminal())
                        assert phone.wait(timeout=36)==0
                    finally:
                        if phone.poll() is None:
                            phone.terminate()
                            phone.wait(timeout=6)
                finally:
                    assert proc.wait(timeout=seconds+8)==0
            after=ready()
            data=read(d/'summary.json')
            assert data['sent']==data['received']==n
            assert not (data['mic'] or data['playback_enabled'] or data['seq_errors'])
            assert after['source_sessions']==before['source_sessions']+1
            assert after['source_blocks']==before['source_blocks']+n
            assert after['profile']=='moderate' and after['preset']=='cafe'
            assert after['restarts']==before['restarts']+1
            assert after['action_serial']==before['action_serial']+1
            assert after['action']==1 and after['action_rc']==0
            assert before['ai_pid']==after['action_pid']!=after['ai_pid']
            assert after['ai_ready_pid']==after['ai_pid']>1
            assert before['small_pid']==after['small_pid']==after['small_ready_pid']>1
            assert after['tx_drops']==before['tx_drops'] and before['trace_lost']==after['trace_lost']
            rows,signals=trace(before,after,n)
            x,rate=sf.read(d/'out.wav',dtype='float32')
            assert x.shape==(n*96,2) and rate==16000 and np.isfinite(x).all()
            peak=np.max(abs(x.reshape(n,-1)),axis=1)
            assert max(peak)<=10**(-6/20)
            np.testing.assert_allclose(peak,[row['peak'] for row in signals],atol=1e-8,rtol=1e-6)
            with (d/'trace.jsonl').open('w') as f:
                for row in rows:
                    print(json.dumps(row,separators=(',',':')),file=f)
            phone=read(d/'phone/take.json')
            assert phone['start']==after['source_sessions']
            sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            report=dict(app=app,session=phone['start'],frames=len(phone['frames']),stats=len(phone['readings']),
                     counters_before={k:before[k] for k in ['source_blocks','blocks','action_serial']},
                     blocks=n,held=len(rows)-n,peak=float(max(peak)),silent=int(sum(peak==0)),
                     restart=dict(main=before['ai_pid'],replacement=after['ai_pid'],backup=after['small_pid'],
                                  serial=after['action_serial'],request_ns=after['action_ns']),
                     observed_taps=phone['events'],
                     hashes={k:sha(d/k) for k in ['in.wav','out.wav','phone/take.json','shell.json',
                              'summary.json','trace.jsonl','timing.csv','build.json']})
            save(d/'record.json',report)
        finally:
            profile('normal','cafe')
    assert ready()['profile']=='normal'
    save(SOURCE/'take.json',{'folder':d.name,'sha256':sha(d/'record.json')})
    print('Validated',report['frames'],'frames and',report['blocks'],'source blocks',flush=True)


if __name__=='__main__':
    record()
