"""Join every archived trace segment, delivered PCM and guest signal log by clock/sequence."""
from transitions import metrics
from timeline import publish
from endurance import D,E,SSH,summarize
import collections,csv,hashlib,json,subprocess
import numpy as np
import soundfile as sf

def verify():
    if not (D/'chaos.jsonl').is_file():
        data=subprocess.check_output(SSH+['cat /data/earshot/logs/earshot-chaos.log'],timeout=30)
        (D/'chaos.jsonl').write_bytes(data)
    summarize()
    result=json.loads((E/'endurance.json').read_text())
    before=json.loads((D/'before.json').read_text())
    after=json.loads((D/'after.json').read_text())
    start=before['blocks']
    stop=after['blocks']
    assert 0<stop-start<1200000
    paths=list(D.glob('trace.jsonl-*'))
    assert paths
    n=stop-start
    time=np.zeros(n,'i8')
    step=np.zeros(n,'i1')
    alert=np.zeros(n,'i1')
    seq=np.full(n,-1,'i8')
    repeated=np.zeros(n,bool)
    checksums={}
    for path in paths:
        content=path.read_bytes()
        digest=hashlib.sha256(content).hexdigest()
        assert path.name.endswith(digest[:12])
        checksums[path.name]=digest
        for line in content.splitlines():
            x=json.loads(line)
            i=x['id']-1-start
            if not 0<=i<n:continue
            assert time[i]==0 or time[i]==x['finish_ns']
            time[i],step[i],alert[i],seq[i],repeated[i]=x['finish_ns'],x['ladder'],x['safety'],x['seq'],x['host_repeat']
    assert time.min()>0 and np.all(time[1:]>=time[:-1]),f'{np.sum(time==0)} missing stamps'
    delivered=seq[~repeated]
    assert np.array_equal(delivered,np.arange(result['blocks']))
    transitions=metrics(D/'out.wav', step[~repeated], alert[~repeated], np.flatnonzero(~repeated))
    (E/'transitions.json').write_text(json.dumps(transitions,indent=2)+'\n')
    delta=np.diff(time)/1e6
    measures=lambda x:np.percentile(x,[50,99,100]).tolist() if len(x) else []
    ladder=lambda steps:dict(zip(['RAW','SMALL','BIG'],np.bincount(steps,minlength=3).tolist()))
    requests=[json.loads(x) for x in (D/'events.jsonl').read_text().splitlines()]
    extra=D/'retries.jsonl'
    retries=[json.loads(x) for x in extra.read_text().splitlines()] if extra.exists() else []
    requests+=retries
    signals=[]
    malformed=0
    for line in (D/'chaos.jsonl').read_text().splitlines():
        if not line.startswith('{'):continue
        try:signals.append(json.loads(line))
        except json.JSONDecodeError:malformed+=1
    result['malformed_guest_action_lines']=malformed
    result['guest_action_log_sha256']=hashlib.sha256((D/'chaos.jsonl').read_bytes()).hexdigest()
    with (E/'signals.jsonl').open('w') as f:
        for item in signals:
            f.write(json.dumps(item,separators=(',',':'))+'\n')
    killed={x['pid']:x['at_ns'] for x in signals if x['action']==1 and x['rc']==0}
    result.update(original_kills=result['kills'],original_hangs=result['hangs'],retries=len(retries))
    rows=[]
    locations=[]
    clean=lambda r:r.get('rc')==0 and 'pid' in r and r['after']>1
    times=[r['duration_s'] for r in requests if clean(r) and r['action']=='kill' and r['pid']!=r['after'] and r['pid'] in killed]
    confirmed={r['pid'] for r in requests if clean(r) and r['action']=='kill' and r['pid']!=r['after'] and r['pid'] in killed}
    assert len(confirmed)==len(times), 'duplicate confirmed PIDs'
    pauses=[r['requested_s'] for r in requests if clean(r) and r['action']=='hang' and r['pid']==r['after']]
    result.update(kills=len(times),hangs=len(pauses),guest_kills_confirmed=len(killed),
        request_to_new_ready_seconds=measures(times),hold_requested_range=[min(pauses),max(pauses)],
        interrupted_pauses=sum(r.get('action')=='hang' and (not clean(r) or r['pid']!=r['after']) for r in requests),
        unconfirmed_restart_polls=sum(r.get('action')=='kill' and (not clean(r) or r['pid']==r['after']) for r in requests))
    with (E/'attempts.jsonl').open('w') as fp:
        for event in requests:
            public={k:v for k,v in event.items() if k not in ('stderr','archive_error')}
            if 'archive_error' in event:public['archive_error']=True
            fp.write(json.dumps(public,separators=(',',':'))+'\n')
    for event in requests:
        if event.get('rc')!=0 or (event['action']=='hang' and event['pid']!=event['after']):continue
        i=max(0,event['blocks']-start-1)
        if event['action']=='kill':
            if not clean(event) or event['pid']==event['after'] or event['pid'] not in killed:continue
            i=max(0,int(time.searchsorted(killed[event['pid']]))-1)
        # A fixed half second from kill. Pauses include their requested hold and 250 ms of recovery.
        j=int(time.searchsorted(time[i]+max(.5,event['requested_s']+.25)*1e9))
        if j<=i+1:continue
        counts=ladder(step[i:j])
        locations.append([event['i'],event['action'],i,j,int(event['requested_s']*1000+.5)])
        rows.append(dict(index=event['i'],action=event['action'],seq=int(seq[i]),duration_s=event['duration_s'],
            requested_s=event['requested_s'],**counts,alert_blocks=int(np.count_nonzero(alert[i:j])),
            max_finish_interval_ms=float(np.max(delta[i:j-1]))))
    rows.sort(key=lambda x:x['index'])
    locations.sort(key=lambda x:x[0])
    assert rows
    publish(E.parents[2]/'site/listen',time,step,alert,repeated,locations)
    with (E/'faults.csv').open('w') as f:
        writer=csv.DictWriter(f,lineterminator="\n",fieldnames=rows[0].keys())
        writer.writeheader();writer.writerows(rows)
    window=[r['max_finish_interval_ms'] for r in rows if r['action']=='kill']
    # Count whole additional missed periods beyond the nominal six milliseconds.
    result.update(trace_rows=n,host_repeats=int(repeated.sum()),ladder=ladder(step[~repeated]),
        finish_interval_ms_p50_p99_max=measures(delta),intervals_over_12ms=int((delta>12).sum()),
        kill_window_maxima_ms_p50_p99_max=measures(window),
        kill_windows_over_12ms=sum(x>12 for x in window),
        max_output_gap_blocks=max(0,int(max(window)//6)-1) if window else None,
        max_any_gap_blocks=max(0,int(max(delta)//6)-1),
        kill_pid_matches=len(window),actions=dict(collections.Counter(x['action'] for x in rows)),
        guest_action_failures=sum(x.get('rc',0)!=0 for x in signals),
        alarm_active_blocks=int(np.count_nonzero(alert)),segments=dict(sorted(checksums.items())))
    with (D/'out.wav').open('rb') as f:
        digest=hashlib.sha256()
        while block:=f.read(2**20):digest.update(block)
        result['wav_sha256']=digest.hexdigest()
    (E/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print({k:v for k,v in result.items() if k!='segments'})
if __name__=='__main__':verify()
