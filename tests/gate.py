"""Evaluate saved V3 evidence. Re-running this audit does not repeat a hundred-minute capture."""
import csv,hashlib,json,statistics,sys
from detector_identity import identity
from pathlib import Path
root=Path(__file__).resolve().parents[1]
E=root/'docs/evidence/full'
checks=[]
def read(name):
    p=E/name
    return json.loads(p.read_text()) if p.is_file() else None
def test(title,ok,detail,*files):
    digests={}
    for name in files:
        path=E/name
        if path.is_file():digests[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        elif ok:ok=None
    checks.append(dict(id=len(checks)+1,title=title,result='OPEN' if ok is None else 'PASS' if ok else 'FAIL',
                       detail=detail,sha256=digests))
parity=read('parity.json')
banks=read('bank_parity.json')
test('Model audio parity',parity and banks and len(parity)==2 and len(banks)==2 and
     all(x['max_abs']<=1e-4 and x['snr_db']>=60 for x in [*parity,*banks.values()]),
     'Output audio only. Speech runs cover 10,000 blocks. Four-bank runs cover 500 blocks. Internal states have separate tolerances.',
     'parity.json','bank_parity.json')
sep,studio,live=read('separation.json'),read('guided.json'),read('hybrid.json')
full=[read(x) for x in ['balanced.json','balanced_hybrid.json']]
ok=None
detail='Awaiting full class scores.'
if sep and studio and live and all(full):
    gains=[sep['big']['speech'],studio['big5']['speech'],live['hybrid']['speech']]
    ok=all(a['n']==200 and a['mean_db'][0]>=6 for a in gains)
    ok=ok and all(len(x)==20 and all(r['n']>=10 for r in x.values()) for x in full)
    detail='Speech SNR gain in dB (speech, studio, live) '+', '.join(f"{a['mean_db'][0]:+.2f}" for a in gains)+'. Strict target applies to every mode. All classes use an additional balanced development set.'
test('Separation and class coverage',ok,detail,'separation.json','guided.json','hybrid.json','balanced.json','balanced_hybrid.json')
pairs=list(csv.DictReader((E/'profiles.csv').open())) if (E/'profiles.csv').exists() else []
groups={k:[float(r['delta']) for r in pairs if r['profile']==k] for k in ('mild','moderate','sloping_hf')}
test('Paired HASPI',all(len(v)==6 and statistics.mean(v)>0 for v in groups.values()) if pairs else None,
     ', '.join(f'{k} {statistics.mean(v):+.3f}' for k,v in groups.items() if v)+' on six 30 s scenes','profiles.csv')
b=read('benchmark.json')
if not b or not all(k in b for k in ('big','small')):b=None
test('100k model steps',b and min(r['blocks'] for r in b.values())>=100000 and b['big']['p99_ms']<=3,
     f"BIG p99 {b['big']['p99_ms']:.3f} ms, SMALL {b['small']['p99_ms']:.3f} ms. BIG target 3 ms, hard limit 4.5 ms." if b else 'Incomplete','benchmark.json')
soak='../revision/soak/'
run=read(soak+'endurance.json')
if run and 'trace_rows' not in run:run=None
continuous=run and not (run['seq_errors'] or run['nonfinite'] or run['zero_pcm'] or run['counters']['tx_drops'] or run['counters']['trace_lost'])
test('1,000 kills',run and continuous and run['kills']>=1000 and run['kill_pid_matches']>=1000 and run['kill_windows_over_12ms']==0 and run['max_output_gap_blocks']<=1,
     f"{run['kills']} confirmed, {run['kill_windows_over_12ms']} half-second windows exceeded 12 ms between outputs. At most one missing period allowed." if run else 'Pending',soak+'endurance.json',soak+'faults.csv',soak+'attempts.jsonl',soak+'signals.jsonl')
test('1,000 pauses',run and continuous and run['hangs']>=1000 and run['actions']['hang']>=1000,
     f"{run['hangs']} completed, {run['interrupted_pauses']} interrupted. Pauses with worker changes excluded." if run else 'Pending',soak+'endurance.json',soak+'faults.csv')
plms=read('../revision/plms.json')
cfg=root/'qnx/workers.plms'
trials=plms['trials'] if plms else []
test('QPLMS restart',plms and plms['service']=='QPLMS' and
     plms['config_sha256']==hashlib.sha256(cfg.read_bytes()).hexdigest() and
     len(trials)==plms['verified_kills']==plms['selected_again']>=20 and
     plms['silent_blocks']==plms['above_double']==0 and
     all(t['old_pid']!=t['new_pid'] and t['warmup_blocks']==4 and
         t.get('return_seq',-1)>=t['first_submission'] and t.get('relative_jump',3)<=2 for t in trials),
     f"{plms['selected_again']}/{len(trials)} returns. Request to ready median {plms['median_ms']:.1f} ms, worst {plms['worst_ms']:.1f} ms. {plms['above_double']} edges above twice the adjacent peak difference. This is a waveform proxy." if plms else 'Pending',
     '../revision/plms.json','../../../qnx/workers.plms')
alarmfile='../../../core/validation/safety90/final_heldout.json'
alarm=read(alarmfile)['summary']
pos='../revision/82741/alarm_route.json'
neg='../revision/negative-82741.json'
route,decoys=read(pos),read(neg)
current=identity()
known=route and route.get('source')==current and route['seed']==82741 and route['events']==500
level=known and alarm['detection_rate']>=.99 and route['detected']>=495 and route['active_delta_db']['at_least_input']>=495
test('Alarm detection and level',level,
     f"Muted audio, {route['detected']}/500 identified. Correct-class p99 {route['latency_ms_p50_p99_max'][1]/1000:.3f} s. {route['active_delta_db']['at_least_input']}/500 at input level across the active event." if known else 'Missing or stale route test.',alarmfile,pos,'../revision/82741/alarm_route.csv')
test('False alerts',known and route['detected']>=495 and decoys and decoys.get('source')==current and
     decoys['seed']==82741 and decoys['seconds']==3600 and len(decoys['events'])==decoys['false_alarms_per_hour']<=1,
     f"{decoys['false_alarms_per_hour']} openings per hour on new mixes including provisional tones. Original detector {alarm['false_alarms_per_hour']}/hour on a separate set. Reused backgrounds." if decoys else 'Pending',alarmfile,pos,neg)
output=read('output.json')
logs=(E/'units.log').read_text() if (E/'units.log').exists() else ''
test('Peak and gain rise',output and len(output)==4 and all(v['peak']<=10**(-6/20) and v['attacks']>=10000 for v in output.values()) and 'limiter PASS attacks=10000' in logs,
     'Maximum drive in four profiles and independent limiter command slew','output.json','units.log')
load=read('load.json')
ready=load and len(load)==6
test('Priority under load',bool(load[-1]['elapsed_over_12ms'] and not load[-2]['elapsed_over_12ms'] and not load[-2]['drops'] and load[-2]['trace_records']==load[-2]['received']) if ready else None,
     'Priority-22 load on four cores. Arrival to output over 12 ms, FIFO 62 versus 10. The network stack runs at 24 in both tests.','load.json')
test('Fallback under load',all(not r['all_zero'] and not r['drops'] and r['trace_records']==r['received'] for r in load[:-1]) and all(any(r['ladder'].get(k,0)>50 for r in load[:-1]) for k in ['BIG','SMALL','RAW']) and load[3]['ladder'].get('SMALL',0)>load[0]['ladder'].get('SMALL',0) and load[4]['ladder'].get('RAW',0)>load[3]['ladder'].get('RAW',0) if ready else None,
     'Measured moves toward SMALL and RAW under load. Perceptual quality need not decline monotonically.','load.json')
security=read('denials.json')
controls=['control probe /dev/earshot/mix','control probe /dev/earshot/horn','denial raise20to63','socket probe']
memory=['denial output shm','denial safety control','denial control mprotect']
test('AI confinement',all(security.get(k)==1 for k in controls+memory) if security else None,
     f"{sum(security.get(k)==1 for k in controls)}/4 control operations returned EPERM. {sum(security.get(k)==13 for k in memory)}/3 direct memory probes returned EACCES. The original audit requires EPERM throughout." if security else 'Pending','denials.json')
ref=read('clarity.json')
guest=read('reference_guest.json')
test('Fitting and compression',ref and guest and len(guest)==3 and len(ref['profiles'])==3 and all(v['worst_db']<=.1 and v['fir_max_abs']<1e-6 for v in ref['profiles'].values()) and all(x['received']==1000 and not x['zero'] for x in guest),
     'Optional 16 kHz reference path against PyClarity. Default demo uses the original compressor.','clarity.json','reference_guest.json')
boundedfile='../revision/safety_timing.json'
bounded=read(boundedfile)
test('Detector compute on host',bounded and bounded['blocks']>=1000000 and bounded['worst_observed_us']<1000,
     f"Host-only computation, maximum {bounded['worst_observed_us']} µs including scheduling." if bounded else 'Pending',boundedfile)
timing=read(soak+'timing.json')
test('Delay inside QNX',timing and all(timing['arrival_to_output_finish'].get(k,{}).get('n',0)>0 for k in ['BIG','SMALL','RAW']) and all(timing['arrival_to_worker_ready'].get(k,{}).get('n',0)>0 for k in ['BIG','SMALL']) and timing.get('safety',{}).get('n',0)>0,
     'Published p50, p99 and maximum by lane, with unstamped blocks counted.',soak+'timing.json')
test('Million-block soak',run and continuous and run['blocks']==1000000 and run['peak']<=10**(-6/20) and
     run['intervals_over_12ms']==0 and run['siren_requests']==run['siren_windows_active']>=60 and level and checks[9]['result']=='PASS' and
     all(checks[i]['result']=='PASS' for i in (4,5)),
     'Requires continuity, peak, fault coverage and every alarm-level guarantee. A nonzero PCM test alone is insufficient.',soak+'endurance.json',pos,'output.json')
boot=read(soak+'boot.json')
test('Cold boot to first PCM',boot and boot['cold_boot_to_first_nonzero_s']>0,'Includes host connection. No physical audio latency.',soak+'boot.json')
assert len(checks)==18
(E/'gate.jsonl').write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in checks))
for r in checks:print(f"{r['id']:2d} {r['result']:4} {r['title']}")
passed=sum(r['result']=='PASS' for r in checks)
print(f'{passed}/18 passed, {sum(r["result"]=="FAIL" for r in checks)} failed, {sum(r["result"]=="OPEN" for r in checks)} open')
sys.exit(0 if passed==18 else 1)
