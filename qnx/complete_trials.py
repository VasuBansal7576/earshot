"""Retry interrupted trials during the reserved tail of the same continuous stream.
Keep the original record intact. Never signal a PID on the development guest.
"""
from endurance import D,clock,stats,signal_worker
import json,random,time

def complete():
    extra=D/'retries.jsonl'
    if extra.exists():raise SystemExit('Retries already recorded')
    while not (D/'after.json').exists():
        events=[json.loads(line) for line in (D/'events.jsonl').read_text().splitlines() if line.endswith('}')]
        if any(e.get('i')==2199 for e in events):break
        if (D/'summary.json').exists():return
        time.sleep(max(.35,min(45,(2199-max((e.get('i',-1) for e in events),default=-1))*1.1)))
    else:return
    # A storm can delay SIGKILL observation beyond the 3 s sampling window
    # and interrupt a later pause. Count only unambiguous host confirmations.
    pending=[e for e in events if e.get('action') in ('kill','hang') and
             (e.get('rc')!=0 or e['after']<=1 or (e['pid']==e['after'])!=(e['action']=='hang'))]
    rng=random.Random(55502)
    rng.shuffle(pending)
    with extra.open('x') as f:
        for i,e in enumerate(pending):
            time.sleep(rng.uniform(.11,.55))
            if (D/'summary.json').exists():break
            st=stats()
            while st['blocks']<=999800 and (st['ai_pid']<=1 or st['ai_ready_pid']!=st['ai_pid']):
                if (D/'summary.json').exists():return
                time.sleep(.1)
                st=stats()
            pid=st['ai_pid']
            if st['blocks']>999800:break
            action=e['action'];t=clock()
            pause=rng.uniform(.15,1.1) if action=='hang' else 0
            cmd=f'kill -STOP {pid} && (sleep {pause:.4f}; kill -CONT {pid})' if pause else 'echo kill_ai > /dev/earshot/chaos'
            result=signal_worker(cmd,pid)
            after=stats()
            while action=='kill' and clock()-t<6 and (after['ai_pid']==pid or after['ai_pid']<=1 or after['ai_ready_pid']!=after['ai_pid']):
                time.sleep(.015)
                after=stats()
            record=dict(i=i+2200,retry_of=e['i'],action=action,pid=pid,after=after['ai_pid'],requested_s=pause,
                duration_s=clock()-t,rc=result.returncode,stderr=result.stderr,blocks=st['blocks'],silent=after['silent_blocks'])
            print(json.dumps(record),file=f,flush=True)
            print(record,flush=True)
            if result.returncode or after['ai_pid']<=1 or (pid==after['ai_pid'])!=(action=='hang'):
                pending.append(e)
if __name__=='__main__':complete()
