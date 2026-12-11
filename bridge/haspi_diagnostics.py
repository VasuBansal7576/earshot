"""Analyze observed runtime timestamps; no hearing-quality metrics."""
from collections import Counter
import json
import numpy as np

def diagnostics(folder,meta):
    rows=[json.loads(line) for line in (folder/'trace.jsonl').read_text().splitlines()]
    sent=[r for r in rows if not r['host_repeat']]
    repeats=[r['seq'] for r in rows if r['host_repeat']]
    meta['host_repeat_sequences']=repeats
    meta['host_repeat_before_end_count']=sum(seq<meta['output_frames']//96-1 for seq in repeats)
    slack=np.array([r['slack_ms'] for r in sent])
    meta['output_timing']=dict(slack_ms_p99=float(np.percentile(slack,99)),slack_ms_p01=float(np.percentile(slack,1)),output_work_ms_p99=float(np.percentile(6-slack,99)),minimum_slack_ms=float(slack.min()))
    if not (folder/'workers.jsonl').exists():return
    arrivals={r['arrival_ns'] for r in sent}
    workers=[json.loads(line) for line in (folder/'workers.jsonl').read_text().splitlines()]
    assert not any(r.get('observer_overrun') for r in workers)
    workers=[r for r in workers if r['arrival_ns'] in arrivals]
    with (folder/'workers.jsonl').open('w') as f:
        for r in workers:f.write(json.dumps(r,separators=(',',':'))+'\n')
    lookup={(r['worker'],r['arrival_ns']):r for r in workers}
    timing={}
    for name in ['BIG','SMALL']:
        own=[r for r in workers if r['worker']==name]
        if not own:continue
        def stats(values):return dict(p50=float(np.percentile(values,50)),p99=float(np.percentile(values,99)),max=max(values))
        timing[name]=dict(records=len(own),step_wall_ms=stats([(r['step_end_ns']-r['step_begin_ns'])/1e6 for r in own]),
            input_to_step_begin_ms=stats([(r['step_begin_ns']-r['arrival_ns'])/1e6 for r in own]),
            input_to_ready_ms=stats([(r['ready_ns']-r['arrival_ns'])/1e6 for r in own]))
    reasons=Counter();raw_reasons=Counter();events=[]
    def reason(r,name):
        field=name.lower()+'_status';status=r[field]
        if status==2:return name+' present but completed after deadline'
        if status==1:return name+' on-time present; core rejected candidate (inspect finite samples)'
        eventual=lookup.get((name,r['arrival_ns']))
        if eventual is None:return name+' absent at decision; no completed result observed (skip/failure)'
        if eventual['ready_ns']>r['arrival_ns']+6000000:return name+' absent at decision; later completed after deadline'
        return name+' absent at decision; eventual timestamp timely but unavailable at read'
    for r in sent:
        if r['ladder']<2:
            why=reason(r,'BIG');reasons[why]+=1
            big=lookup.get(('BIG',r['arrival_ns']))
            events.append(dict(seq=r['seq'],selected_ladder=r['ladder'],safety=r['safety'],
                deadline_ns=r['arrival_ns']+6000000,big_status=r['big_status'],small_status=r['small_status'],
                big_reason=why,small_reason=reason(r,'SMALL') if r['ladder']==0 else None,
                big_eventual_ready_ns=big['ready_ns'] if big else None,
                big_step_wall_ms=(big['step_end_ns']-big['step_begin_ns'])/1e6 if big else None))
        if r['ladder']==0:raw_reasons[reason(r,'SMALL')]+=1
    with (folder/'step_down_events.jsonl').open('w') as f:
        for event in events:f.write(json.dumps(event,separators=(',',':'))+'\n')
    meta['worker_timing']=timing;meta['step_down_reasons']=dict(reasons);meta['raw_step_down_small_reasons']=dict(raw_reasons)
    meta['candidate_status_histogram']={name:{label:sum(r[name.lower()+'_status']==status for r in sent) for label,status in [('absent',0),('on_time',1),('present_late',2)]} for name in ['BIG','SMALL']}
    meta['timing_definition']='ai_step CLOCK_MONOTONIC wall elapsed includes preemption/ORT waits; excludes reset, AGC and restoration. Separate worker-result trace includes completed late results. Absent at decision is an observed state, not a proof of absent eventual computation.'
    meta['step_down_events_path']=str(folder/'step_down_events.jsonl')
    meta['safety_ladder_relationship']='Safety overrides mixer/danger path but does not choose ladder source; deadline/availability independently choose BIG, SMALL or RAW.'
