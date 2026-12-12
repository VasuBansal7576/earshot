"""Bound QNX THRUNNING spans by the next dispatch or deschedule on that CPU."""
import collections, json, re, sys
from pathlib import Path
from source_trace import last_session
root=Path(__file__).resolve().parents[1]
capture=sys.argv[1] if len(sys.argv)>1 else 'field-timing'
lesson=bool(re.fullmatch('lesson-[0-9a-f]{12}',capture))
if not lesson and capture not in ('field-timing','field-kill','field-word'):
    raise ValueError('Unknown trace capture')
d=root/'bridge/out'/capture
if d.resolve()!=d:
    raise ValueError('Unexpected trace directory')
source=(d/'scheduler.txt').read_text(errors='replace')
hz=int(re.search(r'TRACE_CYCLES_PER_SEC:: (\d+)',source)[1])
names={int(pid):name for pid,name in re.findall(r'\n +pid:(\d+)\s+name:[^\n]*?/(earshot-[\w-]+)',source)}
events=[]
current={}
records=[]
for m in re.finditer(r'^t:0x([\da-fA-F]+) CPU:(\d+) THREAD +:(TH\w+) +pid:(\d+) tid:(\d+)',source,re.M):
    stamp,cpu,state,pid,tid=m.groups()
    stamp=int(stamp,16);pid=int(pid);tid=int(tid)
    if cpu in current:
        start,who,thread=current[cpu]
        if state=='THRUNNING' or (who,thread)==(pid,tid):
            del current[cpu]
            if who in names and start<stamp:
                records.append((start,stamp,int(cpu),names[who],thread))
    if state=='THRUNNING':current[cpu]=stamp,pid,tid
assert records and any(row[3]=='earshot-out' for row in records)
origin=min(row[0] for row in records)
for cpu in range(4):
    events.append(dict(name='thread_name',ph='M',pid=1,tid=cpu,args=dict(name=f'QNX CPU {cpu}')))
for start,end,cpu,name,thread in sorted(records):
    events.append(dict(name=name,cat='QNX scheduler',ph='X',ts=round((start-origin)*1e6/hz,3),
        dur=round((end-start)*1e6/hz,3),pid=1,tid=cpu,args={'thread':thread}))
dest=root/'docs/evidence/field/kernel.json'
if capture in ('field-kill','field-word') or lesson:
    sync=json.loads((d/'sync.json').read_text())
    old=sync['action']['pid']
    newer=sync['new_pid']
    def offset(clock):
        assert clock['hz']==hz
        return clock['ns']-(clock['lo']+clock['hi'])*5e8/hz
    drift=offset(sync['after'])-offset(sync['before'])
    base_ns=origin*1e9/hz+offset(sync['before'])
    marker=sync['action'].get('requested_ns',sync['action']['at_ns'])
    stop_us=(marker-base_ns)/1000
    assert abs(drift)<50000 and 0<stop_us<max(e.get('ts',0) for e in events), (drift,stop_us)
    dead=re.search(r'^t:0x([a-fA-F0-9]+) CPU:\d+ THREAD +:THDEAD +pid:'+str(old)+r' tid:1 ',source,re.M)
    assert dead, 'Missing worker death'
    death_us=(int(dead[1],16)-origin)*1e6/hz
    assert -10<death_us-stop_us<100000, (stop_us,death_us)
    for event in events:
        if 'ts' in event:event['ts']=round(event['ts']-stop_us+1e6,3)
    for label,x in [('SIGKILL requested',0),('BIG thread died',death_us-stop_us)]:
        events.append(dict(name=label,ph='i',s='g',ts=x+1e6,pid=1,tid=0))
    events.append(dict(name='thread_name',ph='M',pid=2,tid=0,args=dict(name='Earshot output')))
    data=[]
    lines=last_session([json.loads(line) for line in (d/'output.jsonl').read_text().splitlines()],1400)
    for r in lines:
        t=(r['finish_ns']-marker)/1000
        if not -300000<t<900000:continue
        step=['RAW','SMALL','BIG'][r['ladder']]
        data.append([round(t,2),r['seq'],step,r['peak'],r['host_repeat']])
        events.append(dict(name=step,ph='i',s='t',ts=1e6+t,pid=2,tid=0,args=dict(seq=r['seq'],peak=r['peak'])))
    assert data and any(x[0]<0 for x in data)
    summary=json.loads((d/'summary.json').read_text())
    assert not summary['seq_errors']
    timeline=dict(pids=[old,newer],drift_ns=round(drift,1),death_us=round(death_us-stop_us,2),
        received=summary['received'],silent_blocks=summary['silent_blocks'],blocks=data,
        spans=[[round(e['ts']-1e6,2),e['dur'],e['tid'],e['name'].removeprefix('earshot-')]
            for e in events if e['ph']=='X' and -300000<=e['ts']-1e6<=900000])
    plotted='word-dispatch.json' if capture=='field-word' else 'field-dispatch.json'
    path=d/'dispatch.json' if lesson else root/'site/listen'/plotted
    path.write_text(json.dumps(timeline,separators=(',',':'))+'\n')
    print('kill timeline',len(data),len(timeline['spans']),timeline['drift_ns'],timeline['death_us'])
    dest=dest.with_name('word_kernel.json' if capture=='field-word' else 'crash_kernel.json')
    if lesson:
        dest=d/'kernel.json'
dest.write_text(json.dumps({'traceEvents':events},separators=(',',':'))+'\n')
print('Dispatched spans',collections.Counter(r[3] for r in records))
