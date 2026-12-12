"""Paced endurance test on the isolated guest. Never signal the development VM."""
import gzip,hashlib,json,random,subprocess,time,threading,sys
from http.client import HTTPException
from fault_session import FaultSession
from complete_trials import finish, confirmed
from cold_boot import ROOT,SSH,stats as query_stats
import soundfile as sf
import numpy as np

from trial_paths import selected
TRIAL=selected()
D=TRIAL.captures
E=TRIAL.evidence
clock=time.monotonic
def stats():
    # Heartbeat polling must not tear down an independent PCM stream.
    for attempt in range(15):
        try:return query_stats()
        except (OSError,ValueError,HTTPException):
            if attempt==14:raise
            time.sleep(.25)

def log(record):
    with (D/'events.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
class TraceArchive:
    """Skip previous-boot rotations and avoid moving an unchanged 24 MiB file every poll."""
    names=('trace.jsonl','trace.jsonl.workers.jsonl')

    def guest(self, script):
        return subprocess.check_output(SSH+['cd /data/earshot && { '+script+'; }'],timeout=40)

    def identity(self, path):
        return self.guest(f'if test -s {path}; then stat -c "%i-%s-%Y" {path}; fi').strip()

    def __init__(self):
        self.seen={name:self.identity(name+'.previous') for name in self.names}
        (D/'prior-rotations.json').write_text(json.dumps({k:v.decode() for k,v in self.seen.items()})+'\n')

    def pull(self,final=False):
        for name in self.names:
            for suffix in (['.previous',''] if final else ['.previous']):
                path=name+suffix
                tag=self.identity(path)
                if not tag or (suffix and tag==self.seen[name]):
                    continue
                # Read each immutable rotation once. The digest names the uncompressed bytes.
                # Recheck stat in case a rename landed between the size check and open.
                raw=self.guest('on -p 5 gzip -1c '+path)
                data=gzip.decompress(raw)
                target=D/(name+'-'+hashlib.sha256(data).hexdigest()[:12])
                if not target.exists():
                    target.write_bytes(data)
                if suffix and tag==self.identity(path):
                    self.seen[name]=tag

def archive(stop,segments):
    while not stop.wait(160):
        try:segments.pull()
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
    assert before['engine']=='onnxruntime' and before['ai_ready_pid']>0 and before['high_res_timer']
    assert not before['streaming'] and before['action_serial']==0
    # Only the private test appliance is addressed, never development ports.
    assert SSH[2]=='2233'
    (D/'before.json').write_text(json.dumps(before))
    rng=random.Random(55501)
    schedule=['kill']*1000+['hang']*1000+['loud_attack']*120+['inject_siren']*60+['cpu_storm']*20
    rng.shuffle(schedule)
    pauses=[rng.uniform(.1,5) if a=='hang' else 0 for a in schedule]
    gaps=[rng.uniform(.65,2.1) for _ in schedule]
    scale=(5820-sum(pauses))/sum(gaps)
    segments=TraceArchive()
    stop=threading.Event()
    thread=threading.Thread(target=archive,args=(stop,segments),daemon=True);thread.start()
    base=clock()
    stream=subprocess.Popen([sys.executable,ROOT/'bridge/earshot_world.py','--port','7100','--io-timeout','120','--no-play','--scene','talk_with_friend','--seconds','6000','--capture',D],stdout=(D/'bridge.log').open('w'),stderr=subprocess.STDOUT)
    control=FaultSession(7101)
    attempts=[]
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
            request=clock()
            if st['ai_pid']<=1 or st['ai_pid']!=st['ai_ready_pid']:
                record=dict(action=action,error='worker unavailable',requested_s=pause,rc=125)
            else:
                record=control.request(action,pause,st)
            record.update(i=i,host_s=request-base)
            attempts.append(record)
            log(record)
            due+=pause
            if i%25==0:print(i,st['blocks'],st['silent_blocks'],flush=True)
        # Retry only unconfirmed trials, in the same uninterrupted recording.
        finish(D,attempts,stats,control,stream,base)
        # Preserve slow runs in full. A genuine stream error is still fatal.
        if stream.wait(timeout=1600):raise RuntimeError('Capture failed')
    finally:
        stop.set();thread.join()
        control.close()
        if stream.poll() is None:stream.terminate();stream.wait()
        segments.pull(True)
        (D/'after.json').write_text(json.dumps(stats()))
    summarize()

def summarize():
    summary=json.loads((D/'summary.json').read_text())
    events=[json.loads(x) for x in (D/'events.jsonl').read_text().splitlines()]
    before,after=[json.loads((D/(n+'.json')).read_text()) for n in ['before','after']]
    delta={k:after[k]-before[k] for k in ['restarts','silent_blocks','tx_drops','trace_lost','miss_host','miss_ai','late_ticks','alarms','safety_missing','invalid_input','source_blocks','blocked_ticks','protected_blocks','intervals_over_12ms']}
    peak=0;silent=0;nonfinite=0
    info=sf.info(D/'out.wav')
    if info.frames!=summary['received']*96 or info.channels!=2 or info.samplerate!=16000:
        raise ValueError('Capture format differs from the returned block count')
    for x in sf.blocks(D/'out.wav',blocksize=96000):
        nonfinite+=int((~np.isfinite(x)).sum())
        peak=max(peak,float(np.max(abs(x))))
        silent+=int((np.max(abs(x.reshape(-1,192)),axis=1)==0).sum())
    kills=[r['duration_s'] for r in events if r.get('action')=='kill' and confirmed(r)]
    hangs=[r['requested_s'] for r in events if r.get('action')=='hang' and confirmed(r)]
    result=dict(blocks=summary['received'],seq_errors=summary['seq_errors'],peak=peak,nonfinite=nonfinite,zero_pcm=silent,counters=delta,
        trial=TRIAL.name,host_conditions=TRIAL.conditions,wfi_spin_us=TRIAL.spin_us,
        kills=len(kills),hangs=len(hangs),request_to_new_ready_seconds=np.percentile(kills,[50,99,100]).tolist() if kills else [],
        hold_requested_range=[min(hangs),max(hangs)] if hangs else [],archive_errors=sum('archive_error' in x for x in events))
    (E/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
if __name__=='__main__':
    if '--summary' in sys.argv:summarize()
    else:run()
