"""Join every archived trace segment, delivered PCM and guest signal log by clock/sequence."""
from transitions import metrics
from complete_trials import confirmed as acknowledged
from fault_session import ACTIONS
from timeline import publish
from delivery import late_intervals,host_delivery
from endurance import D,E,ROOT,SSH,TRIAL,summarize
import collections,csv,hashlib,json,subprocess
import numpy as np
import soundfile as sf


def audit_pcm(folder,reference,blocks):
    """Compare the full transmitted signal against the seeded scene, then count low-energy returns."""
    original,rate=sf.read(reference,dtype='float32',always_2d=True)
    assert rate==16000 and original.shape==(480000,2) and np.isfinite(original).all()
    assert blocks%5000==0
    source_digest=hashlib.sha256()
    output_digest=hashlib.sha256()
    zeros=near=lost=0
    with sf.SoundFile(folder/'in.wav') as source, sf.SoundFile(folder/'out.wav') as output:
        for file in (source,output):
            assert file.samplerate==rate and file.channels==2 and file.frames==blocks*96 and file.subtype=='FLOAT'
        for i in range(blocks//5000):
            x,y=[f.read(480000,dtype='float32') for f in (source,output)]
            if not np.array_equal(x,original):
                raise ValueError(f'Transmitted input differs from source scene on loop {i+1}')
            assert np.isfinite(y).all()
            source_digest.update(x.astype('<f4',copy=False).tobytes())
            output_digest.update(y.astype('<f4',copy=False).tobytes())
            xx,yy=[a.reshape(-1,192) for a in (x,y)]
            empty=np.max(abs(yy),axis=1)==0
            zeros+=int(empty.sum())
            lost+=int((empty & (np.max(abs(xx),axis=1)>0)).sum())
            near+=int(((np.mean(xx**2,axis=1)>1e-6) & (np.mean(yy**2,axis=1)<1e-10)).sum())
    return dict(reference='talk_with_friend',source_loops=blocks//5000,
                reference_pcm_sha256=hashlib.sha256(original.astype('<f4').tobytes()).hexdigest(),
                sent_pcm_sha256=source_digest.hexdigest(),returned_pcm_sha256=output_digest.hexdigest(),
                frames=blocks*96,identical_input=True,all_zero=zeros,unexpected_zero=lost,
                near_silence=near,definition='Input RMS above -60 dBFS and output RMS below -100 dBFS, per stereo block.')

def verified_trials(attempts,signals):
    """Only count exact guest records, with both stop and resume where applicable."""
    actions={}
    resumes={}
    for row in signals:
        index=resumes if row["action"]=="resume_ai" else actions
        if row["serial"] in index:
            raise ValueError("Duplicate guest event")
        index[row["serial"]]=row
    used=set()
    for event in attempts:
        if not acknowledged(event):continue
        key=event['serial']
        signal=actions.get(key)
        if (not signal or signal['rc'] or signal['pid']!=event['pid'] or
            signal['action']!=ACTIONS[event['action']] or signal['at_ns']!=event['guest_ns']):
            continue
        if event['action']=='hang':
            finish=resumes.get(key)
            if (not finish or finish['rc'] or finish['pid']!=signal['pid'] or
                finish['at_ns']!=event['resume_ns'] or
                signal['hold_us']!=round(event['requested_s']*1_000_000) or
                finish['at_ns']-signal['at_ns']<signal['hold_us']*1000):continue
        if key in used:raise ValueError("Duplicate confirmed trial")
        used.add(key)
        yield event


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
    arrival=np.zeros(n,'i8')
    safety_ns=np.zeros(n,'i8')
    work_us=np.zeros(n,'f8')
    worker_ns={key:np.zeros(n,'i8') for key in ['BIG','SMALL']}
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
            arrival[i]=x['arrival_ns']
            safety_ns[i]=x.get('safety_ready_ns',0)
            work_us[i]=(6-x['slack_ms'])*1e3
            for key,values in worker_ns.items():
                values[i]=x.get(key.lower()+'_ready_ns',0)
            time[i],step[i],alert[i],seq[i],repeated[i]=x['finish_ns'],x['ladder'],x['safety'],x['seq'],x['host_repeat']
    assert time.min()>0 and np.all(time[1:]>=time[:-1]),f'{np.sum(time==0)} missing stamps'
    assert not repeated[0] and np.all(seq[1:][repeated[1:]]==seq[:-1][repeated[1:]])
    delivered=seq[~repeated]
    assert np.array_equal(delivered,np.arange(result['blocks']))
    transitions=metrics(D/'out.wav', step[~repeated], alert[~repeated], np.flatnonzero(~repeated))
    (E/'transitions.json').write_text(json.dumps(transitions,indent=2)+'\n')
    delta=np.diff(time)/1e6
    misses=late_intervals(arrival,time,repeated,step,safety_ns,work_us,seq)
    (E/'late.json').write_text(json.dumps(misses,indent=2)+'\n')
    result['host_delivery']=host_delivery(D/'timing.csv',len(delivered))
    measures=lambda x:np.percentile(x,[50,99,100]).tolist() if len(x) else []
    # Include every non-held output and report missing stamps explicitly.
    def delay(values,mask):
        present=mask & (values>0)
        elapsed=(values[present]-arrival[present])/1e6
        assert np.all(elapsed>=0)
        return dict(n=len(elapsed),unstamped=int(mask.sum())-len(elapsed),
                    **dict(zip(('median_ms','p99_ms','max_ms'),measures(elapsed))))
    timing=dict(arrival_to_output_finish={k:delay(time,(step==i)&~repeated)
                                          for i,k in enumerate(['RAW','SMALL','BIG'])},
                arrival_to_worker_ready={k:delay(v,~repeated) for k,v in worker_ns.items()},
                safety=delay(safety_ns,~repeated),repeats_excluded=int(repeated.sum()))
    (E/'timing.json').write_text(json.dumps(timing,indent=2)+'\n')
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
    sirens=[x['at_ns'] for x in signals if x['action']==5 and x['rc']==0]
    result['siren_requests']=len(sirens)
    # A pre-existing alert can be from the scene's own passing siren.
    result['preexisting_sirens']=sum(bool(alert[max(0,time.searchsorted(t)-1)]==1) for t in sirens)
    result['siren_windows_active']=sum(bool((alert[time.searchsorted(t):time.searchsorted(t+3000000000)]==1).any()) for t in sirens)
    killed={x['pid']:x['at_ns'] for x in signals if x['action']==1 and x['rc']==0}
    result.update(original_kills=result['kills'],original_hangs=result['hangs'],retries=len(retries))
    rows=[]
    locations=[]
    verified=list(verified_trials(requests,signals))
    valid={r["i"] for r in verified}
    clean=lambda r:r.get("i") in valid
    durations=[(x['resume_ns']-x['guest_ns'])/1e9 for x in verified if x['action']=='hang']
    result.update(verified_pauses=len(durations),pause_seconds_p50_p99_max=measures(durations),
                  guest_action_count=len(signals),verified_actions=len(verified))
    times=[r['duration_s'] for r in requests if clean(r) and r['action']=='kill' and r['pid']!=r['after'] and r['pid'] in killed]
    confirmed={r['pid'] for r in requests if clean(r) and r['action']=='kill' and r['pid']!=r['after'] and r['pid'] in killed}
    assert len(confirmed)==len(times), 'duplicate confirmed PIDs'
    pauses=[r['requested_s'] for r in requests if clean(r) and r['action']=='hang' and r['pid']==r['after']]
    result.update(kills=len(times),hangs=len(pauses),guest_kills_confirmed=len(killed),
        request_to_new_ready_seconds=measures(times),hold_requested_range=[min(pauses),max(pauses)] if pauses else [],
        interrupted_pauses=sum(r.get('action')=='hang' and (not clean(r) or r['pid']!=r['after']) for r in requests),
        unconfirmed_restart_polls=sum(r.get('action')=='kill' and (not clean(r) or r['pid']==r['after']) for r in requests))
    with (E/'attempts.jsonl').open('w') as fp:
        for event in requests:
            public={k:v for k,v in event.items() if k not in ('stderr','archive_error')}
            if 'archive_error' in event:public['archive_error']=True
            fp.write(json.dumps(public,separators=(',',':'))+'\n')
    for event in requests:
        if not clean(event):continue
        stamp=event['guest_ns']
        if not time[0]<=stamp<time[-1]:continue
        i=max(0,int(time.searchsorted(stamp))-1)
        # Include both intervals straddling the observation window, so a
        # scheduling pause spanning its far edge cannot disappear.
        end=event['resume_ns']+250000000 if event['action']=='hang' else stamp+500000000
        j=min(n,int(time.searchsorted(end))+1)
        if j<=i+1:continue
        counts=ladder(step[i:j])
        locations.append([event['i'],event['action'],i,j,int(event['requested_s']*1000+.5)])
        rows.append(dict(index=event['i'],action=event['action'],seq=int(seq[i]),duration_s=event['duration_s'],
            requested_s=event['requested_s'],**counts,alert_blocks=int(np.count_nonzero((alert[i:j]>0)&(alert[i:j]<6))),
            max_finish_interval_ms=float(np.max(delta[i:j-1]))))
    rows.sort(key=lambda x:x['index'])
    locations.sort(key=lambda x:x[0])
    assert rows
    target=TRIAL.timeline
    target.mkdir(parents=True,exist_ok=True)
    publish(target,time,step,np.where(alert==6,0,alert),repeated,locations,misses)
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
        alarm_active_blocks=int(np.count_nonzero((alert>0)&(alert<6))),monitor_unavailable_blocks=int((alert==6).sum()),
        source_intervals_over_12ms=int((np.diff(arrival[~repeated])>12_000_000).sum()),
        intervals_over_12ms_after_late_tick=sum((x['trigger_interval_ms'] or 0)>12 for x in misses),
        intervals_over_12ms_without_tick_stamp=sum(x['trigger_interval_ms'] is None for x in misses),
        worst_output_work_us=float(np.max(work_us)),
        segments=dict(sorted(checksums.items())))
    result['pcm']=audit_pcm(D,ROOT/'world/out/talk_with_friend/mix_binaural.wav',len(delivered))
    assert result['zero_pcm']==result['pcm']['all_zero']
    with (D/'out.wav').open('rb') as f:
        digest=hashlib.sha256()
        while block:=f.read(2**20):digest.update(block)
        result['wav_sha256']=digest.hexdigest()
    (E/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print({k:v for k,v in result.items() if k!='segments'})
if __name__=='__main__':verify()
