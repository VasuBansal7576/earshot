#!/usr/bin/env python3
"""Summarize only controlled shipping-detector captures, never held-out data."""
import csv,hashlib,json,math
from pathlib import Path
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];E=ROOT/'qnx/evidence/shipping';E.mkdir(exist_ok=True)
names=['shipping-siren-isolated','shipping-moderate','shipping-moderate-alarm-free'];summary={};levels={}
for name in names:
    folder=ROOT/'bridge/out'/name;s=json.loads((folder/'acceptance.json').read_text());rows=[json.loads(l) for l in (folder/'trace.jsonl').read_text().splitlines()]
    episodes=[];active=None
    for t in rows:
        if t['safety']:
            if active is None:active=dict(start_seq=t['seq'],start_arrival_ns=t['arrival_ns'],classes=[])
            active['end_seq']=t['seq'];active['end_arrival_ns']=t['arrival_ns']
            if t['safety'] not in active['classes']:active['classes'].append(t['safety'])
        elif active is not None:episodes.append(active);active=None
    if active is not None:active['censored_at_capture_end']=True;episodes.append(active)
    for ep in episodes:ep['start_audio_s']=ep['start_seq']*.006;ep['end_audio_s']=(ep['end_seq']+1)*.006
    y,_=sf.read(folder/'out.wav',dtype='float32',always_2d=True);peak=float(np.max(np.abs(y)))
    result=dict(frames=s['output_frames'],captured_seconds=s['bridge']['seconds_captured'],fit=s['guest_before']['profile'],preset=s['guest_before']['preset'],output_rms_dbfs=s['output_rms_dbfs'],exact_zero_blocks=s['bridge']['silent_blocks'],unexpected_silent_blocks=s['unexpected_silent_blocks'],near_silent_total=s['near_silent_blocks'],near_silent_post_startup=s['post_startup_near_silent_blocks'],startup_guard_frames=s['startup_guard_frames'],source_loops=s['bridge']['source_loops'],safety_episodes=episodes,safety_episode_count=len(episodes),nonzero_safety_trace_blocks=sum(t['safety']!=0 for t in rows),peak_dbfs=20*math.log10(max(peak,1e-30)),minimum_output_processing_slack_ms=min(t['slack_ms'] for t in rows),negative_output_processing_slack_records=sum(t['slack_ms']<0 for t in rows),trace_records=len(rows),alarms_counter_delta=s['guest_after']['alarms']-s['guest_before']['alarms'],capture_sha256={f:hashlib.sha256((folder/f).read_bytes()).hexdigest() for f in ('in.wav','out.wav','trace.jsonl')})
    if name=='shipping-moderate':
        result['known_source_siren_windows_s']=[[12,21],[42,51]]
        unmatched=[ep for ep in episodes if ep['classes']!=[1] or not any(ep['start_audio_s']>=lo and ep['end_audio_s']<=hi+2.5 for lo,hi in result['known_source_siren_windows_s'])]
        result['unmatched_episode_count']=len(unmatched);result['interpretation']='Original scene includes a siren; report true-danger episodes rather than call them false alerts. 2.5s matching allowance covers detector hold/block timing, not a detector-rate estimate.'
    if name=='shipping-moderate-alarm-free':
        result['false_alert_episodes']=len(episodes);result['expected_false_alert_episodes']=0;result['expected_zero_check_passed']=len(episodes)==0
        result['source_metadata']=str((ROOT/'bridge/out/shipping-alarm-free-cafe-source/source.json').relative_to(ROOT))
    summary[name]=result;levels[name]=s['rms_by_second']
rows=[json.loads(l) for l in (ROOT/'bridge/out/shipping-siren-isolated/trace.jsonl').read_text().splitlines()]
actions=[json.loads(l) for l in (ROOT/'qnx/logs/shipping-chaos.log').read_text().splitlines() if l.startswith('{')]
action=next(a for a in actions if a['action']==5);onset=next(t for t in rows if t['arrival_ns']>=action['at_ns']);first=next(t for t in rows if t['safety'])
valid=first['arrival_ns']>=onset['arrival_ns']
summary['siren_latency']=dict(valid_fresh_onset=valid,guest_request_ns=action['at_ns'],estimated_onset_seq=onset['seq'],estimated_onset_arrival_ns=onset['arrival_ns'],first_flag_seq=first['seq'],first_flag_class=first['safety'],first_flag_arrival_ns=first['arrival_ns'],first_flag_finish_ns=first['finish_ns'],onset_to_flag_input_ms=(first['arrival_ns']-onset['arrival_ns'])/1e6,request_to_flag_output_finish_ms=(first['finish_ns']-action['at_ns'])/1e6,onset_uncertainty_ms=6,meets_50ms_target=valid and (first['arrival_ns']-onset['arrival_ns'])<=50000000,definition='First input publication at/after guest action is estimated injected-audio onset. Block resolution is6ms. Class must be0 before onset; earlier active flags invalidate latency.')
(E/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
with (E/'rms-levels.csv').open('w') as f:
    w=csv.writer(f);w.writerow(['run','second','input_rms_dbfs','output_rms_dbfs'])
    for name,lv in levels.items():
        for t in lv:w.writerow([name,t['second'],t['input_dbfs'],t['output_dbfs']])
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(2,1,figsize=(11,7),layout='constrained')
for name,color,label in [('shipping-moderate','#168f8b','Original café (includes known sirens)'),('shipping-moderate-alarm-free','#d08720','Café with siren stem subtracted')]:
    lv=levels[name];x=[t['second']+.5 for t in lv];a=ax[0] if name=='shipping-moderate' else ax[1]
    a.plot(x,[t['input_dbfs'] for t in lv],color='#929ca6',lw=1,label='Sent input')
    a.plot(x,[t['output_dbfs'] for t in lv],color=color,lw=1.8,label='Returned QNX output')
    a.set_title(f"{label} — {summary[name]['safety_episode_count']} nonzero safety episodes")
    for i,ep in enumerate(summary[name]['safety_episodes']):a.axvspan(ep['start_audio_s'],ep['end_audio_s'],color='#ce5a5a',alpha=.12,label='Safety active' if i==0 else None)
    a.set(xlim=(0,60),ylim=(-55,0),ylabel='One-second RMS (dBFS)',xlabel='Captured audio time (s)');a.grid(alpha=.18);a.legend(loc='lower left')
for i,(lo,hi) in enumerate(((12,21),(42,51))):ax[0].axvspan(lo,hi,color='#6b9e7c',alpha=.12,label='Known source siren' if i==0 else None)
ax[0].legend(loc='lower left',ncol=2)
fig.suptitle('Shipping detector · café +6/−20 dB · moderate fitting · no playback',fontsize=13)
fig.savefig(ROOT/'qnx/screens/output-rms-shipping.png',dpi=160)
print(json.dumps(summary,indent=2))
