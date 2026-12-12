"""Paced endurance test on the isolated guest. Never signal the development VM."""
import hashlib,json,random,subprocess,time,threading,sys
from http.client import HTTPException
from pathlib import Path
from cold_boot import ROOT,SSH,stats as query_stats
import soundfile as sf
import numpy as np

D=ROOT/'bridge/out/endurance-v2'
E=ROOT/'docs/evidence/revision/soak'
clock=time.monotonic
def stats():
    # Heartbeat polling must not tear down an independent PCM stream.
    for attempt in range(15):
        try:return query_stats()
        except (OSError,ValueError,HTTPException):
            if attempt==14:raise
            time.sleep(.25)

def signal_worker(cmd,pid):
    try:
        return subprocess.run(SSH+[cmd],capture_output=True,text=True,timeout=45)
    except (subprocess.TimeoutExpired,OSError):
        if cmd.startswith('kill -STOP') and pid>1 and stats()['ai_pid']==pid:
            # A timed-out remote shell may have missed the CONT.
            try:subprocess.run(SSH+[f'kill -CONT {pid}'],timeout=20,check=False)
            except (subprocess.TimeoutExpired,OSError):pass
        return subprocess.CompletedProcess([],124,'','unconfirmed control delivery')

def log(record):
    with (D/'events.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
def pull(final=False):
    for name in ('trace.jsonl','trace.jsonl.workers.jsonl'):
        for suffix in (['.previous',''] if final else ['.previous']):
            path=name+suffix
            data=subprocess.check_output(SSH+[f'cd /data/earshot && if test -s {path}; then cat {path}; fi'],timeout=40)
            if not data:continue
            target=D/(name+'-'+hashlib.sha256(data).hexdigest()[:12])
            if not target.exists():target.write_bytes(data)
def archive(stop):
    while not stop.wait(160):
        try:pull()
        except Exception as exc:log({'archive_error':str(exc)})
def wait_for(proc,t):
    while clock()<t:
        if proc.poll() is not None:raise RuntimeError('Stream stopped')
        time.sleep(min(.2,max(0,t-clock())))
def run():
    D.mkdir(parents=True,exist_ok=False)
    E.mkdir(parents=True,exist_ok=True)
    (D/'events.jsonl').touch()
    before=stats()
    assert before['engine']=='onnxruntime' and before['ai_ready_pid']>0
    (D/'before.json').write_text(json.dumps(before))
    rng=random.Random(55501)
    schedule=['kill']*1000+['hang']*1000+['loud_attack']*120+['inject_siren']*60+['cpu_storm']*20
    rng.shuffle(schedule)
    pauses=[rng.uniform(.1,5) if a=='hang' else 0 for a in schedule]
    gaps=[rng.uniform(.65,2.1) for _ in schedule]
    scale=(5820-sum(pauses))/sum(gaps)
    stop=threading.Event()
    thread=threading.Thread(target=archive,args=(stop,),daemon=True);thread.start()
    base=clock()
    stream=subprocess.Popen([sys.executable,ROOT/'bridge/earshot_world.py','--port','7100','--io-timeout','120','--no-play','--scene','talk_with_friend','--seconds','6000','--capture',D],stdout=(D/'bridge.log').open('w'),stderr=subprocess.STDOUT)
    retry=subprocess.Popen([sys.executable,ROOT/'qnx/complete_trials.py'])
    try:
        due=base+3
        for i,(action,pause,gap) in enumerate(zip(schedule,pauses,gaps)):
            due+=gap*scale
            wait_for(stream,due)
            st=stats()
            until=clock()+12
            while (st['ai_pid']<=1 or st['ai_pid']!=st['ai_ready_pid']) and clock()<until:
                time.sleep(.1)
                st=stats()
            pid=int(st['ai_pid'])
            if pid<=1 or pid!=st['ai_ready_pid']:
                log(dict(action=action,error='worker unavailable',i=i));continue
            t=clock()
            if action=='hang':
                # The development shell cannot accidentally signal a local PID.
                cmd=f'kill -STOP {pid} && (sleep {pause:.4f}; kill -CONT {pid})'
            elif action=='kill':cmd='echo kill_ai > /dev/earshot/chaos'
            else:cmd=f'echo {action} > /dev/earshot/chaos'
            result=signal_worker(cmd,pid)
            due+=pause
            after=stats()
            if action=='kill':
                while (after['ai_pid']==pid or after['ai_ready_pid']!=after['ai_pid'] or after['ai_pid']<=1) and clock()-t<3:
                    time.sleep(.01);after=stats()
            log(dict(action=action,requested_s=pause,host_s=t-base,duration_s=clock()-t,rc=result.returncode,
                     stderr=result.stderr,pid=pid,after=after['ai_pid'],blocks=st['blocks'],silent=after['silent_blocks'],i=i))
            if i%25==0:print(i,st['blocks'],after['silent_blocks'],flush=True)
        # Preserve slow runs in full. A genuine stream error is still fatal.
        if stream.wait(timeout=1600):raise RuntimeError('Capture failed')
    finally:
        stop.set();thread.join()
        if stream.poll()!=0:retry.terminate()
        if stream.poll() is None:stream.terminate();stream.wait()
        pull(True)
        (D/'after.json').write_text(json.dumps(stats()))
    retry.wait(timeout=100)
    summarize()

def summarize():
    summary=json.loads((D/'summary.json').read_text())
    events=[json.loads(x) for x in (D/'events.jsonl').read_text().splitlines()]
    before,after=[json.loads((D/(n+'.json')).read_text()) for n in ['before','after']]
    delta={k:after[k]-before[k] for k in ['restarts','silent_blocks','tx_drops','trace_lost','miss_host','miss_ai','late_ticks','alarms']}
    peak=0;silent=0;nonfinite=0
    for x in sf.blocks(D/'out.wav',blocksize=96000):
        nonfinite+=int((~np.isfinite(x)).sum())
        peak=max(peak,float(np.max(abs(x))))
        silent+=int((np.max(abs(x.reshape(-1,192)),axis=1)==0).sum())
    kills=[r['duration_s'] for r in events if r.get('action')=='kill' and r.get('rc')==0 and r['pid']!=r['after']]
    hangs=[r['requested_s'] for r in events if r.get('action')=='hang' and r.get('rc')==0 and r['pid']==r['after']]
    result=dict(blocks=summary['received'],seq_errors=summary['seq_errors'],peak=peak,nonfinite=nonfinite,zero_pcm=silent,counters=delta,
        kills=len(kills),hangs=len(hangs),request_to_new_ready_seconds=np.percentile(kills,[50,99,100]).tolist() if kills else [],
        hold_requested_range=[min(hangs),max(hangs)] if hangs else [],archive_errors=sum('archive_error' in x for x in events))
    (E/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
if __name__=='__main__':
    if '--summary' in sys.argv:summarize()
    else:run()
