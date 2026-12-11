#!/usr/bin/env python3
"""Derive report tables and a PNG from captured samples/trace; no audio playback."""
import collections,csv,json,math
from pathlib import Path
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'qnx/evidence';OUT.mkdir(exist_ok=True)
allrows=[json.loads(line) for line in (ROOT/'qnx/logs/trace-real-full.jsonl').read_text().splitlines()]
finalrows=[json.loads(line) for line in (ROOT/'qnx/logs/trace-final.jsonl').read_text().splitlines()]
names=['real-normal','real-moderate','real-kills','real-storm','real-loud','real-siren','real-storm-ai-cores','real-hang']
summary={};levels={}
def rms_db(a):
    return float(20*np.log10(max(1e-30,np.sqrt(np.mean(a*a)))))
for name in names:
    folder=ROOT/'bridge/out'/name;s=json.loads((folder/'acceptance.json').read_text())
    rows=finalrows if name in ('real-storm-ai-cores','real-hang') else allrows
    tracefile=folder/'trace.jsonl'
    if tracefile.exists():rs=[json.loads(l) for l in tracefile.read_text().splitlines()]
    else:rs=[r for r in rows if s['guest_before']['blocks']<r['id']<=s['guest_after']['blocks']]
    (folder/'trace.jsonl').write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rs))
    x,sr=sf.read(folder/'in.wav',dtype='float32',always_2d=True);y,_=sf.read(folder/'out.wav',dtype='float32',always_2d=True)
    xb=x.reshape(-1,96,2).astype(float);yb=y.reshape(-1,96,2).astype(float)
    ir=np.sqrt(np.mean(xb**2,axis=(1,2)));yr=np.sqrt(np.mean(yb**2,axis=(1,2)));near=(ir>1e-3)&(yr<1e-5)
    lv=[]
    for second in range(math.ceil(len(y)/sr)):
        a=x[second*sr:(second+1)*sr].astype(float);b=y[second*sr:(second+1)*sr].astype(float)
        lv.append(dict(second=second,input_dbfs=rms_db(a),output_dbfs=rms_db(b)))
    levels[name]=lv
    peak=float(np.max(np.abs(y)));valid=[r for r in rs if not r['host_repeat']]
    result=dict(frames=len(y),seconds=len(y)/sr,silent_blocks=int(np.sum(~np.any(yb,axis=(1,2)))),near_silent_blocks=int(np.sum(near)),post_startup_near_silent_blocks=int(np.sum(near[2:])),near_silent_indices=np.flatnonzero(near).tolist(),overall_rms_dbfs=s['output_rms_dbfs'],peak=peak,peak_dbfs=20*math.log10(max(1e-30,peak)),ceiling_dbfs=s['guest_after']['ceiling_dbfs'],elapsed_s=s['bridge']['elapsed_s'],round_trip_ms=s['bridge']['host_round_trip_ms'],restart_ms=s.get('restart_ms'),kill_count=s['kill_count'],trace_records=len(rs),rendered_ladder=dict(collections.Counter(str(r['ladder']) for r in valid)),eligible_ai_candidate=dict(collections.Counter(str(r.get('ai_candidate',0)) for r in valid)),host_held_blocks=sum(r['host_repeat'] for r in rs),min_output_processing_slack_ms=min(r['slack_ms'] for r in rs),negative_output_processing_slack=sum(r['slack_ms']<0 for r in rs),max_limiter_gr_db=max(r['gr_db'] for r in rs),alarms_delta=s['guest_after']['alarms']-s['guest_before']['alarms'])
    summary[name]=result
# Siren timestamp is from the guest action log, not host clock.
actions=[json.loads(line) for line in (ROOT/'qnx/logs/chaos-post-startup-final.log').read_text().splitlines() if line.startswith('{')]
action=next(a for a in actions if a['action']==5)
s=json.loads((ROOT/'bridge/out/real-siren/acceptance.json').read_text());rs=[json.loads(l) for l in (ROOT/'bridge/out/real-siren/trace.jsonl').read_text().splitlines()]
onset=next(r for r in rs if r['arrival_ns']>=action['at_ns']);flag=next(r for r in rs if r['safety']!=0)
assert flag['seq']>=onset['seq'],'Prior safety state invalidates onset timing'
summary['siren_latency']=dict(chaos_request_ns=action['at_ns'],estimated_first_injected_seq=onset['seq'],estimated_first_injected_arrival_ns=onset['arrival_ns'],first_safety_seq=flag['seq'],first_safety_class=flag['safety'],first_safety_arrival_ns=flag['arrival_ns'],first_safety_finish_ns=flag['finish_ns'],input_block_latency_ms=(flag['arrival_ns']-onset['arrival_ns'])/1e6,request_to_first_safety_finish_ms=(flag['finish_ns']-action['at_ns'])/1e6,onset_uncertainty_ms=6,definition='First input publication at/after guest chaos timestamp estimates physical injection onset, with one 6ms block uncertainty. First flagged output trace gives class and publication/finish timestamps.')
(OUT/'acceptance-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
with (OUT/'rms-levels.csv').open('w') as f:
    w=csv.writer(f);w.writerow(['run','second','input_rms_dbfs','output_rms_dbfs'])
    for name,lv in levels.items():
        for r in lv:w.writerow([name,r['second'],f"{r['input_dbfs']:.6f}",f"{r['output_dbfs']:.6f}"])
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,axes=plt.subplots(3,1,figsize=(11,9),layout='constrained')
for name,color,label in [('real-normal','#008b8b','Normal fitting'),('real-moderate','#d38b1c','Moderate fitting')]:
    v=levels[name];axes[0].plot([r['second']+.5 for r in v],[r['output_dbfs'] for r in v],color=color,label=label,lw=1.8)
v=levels['real-normal'];axes[0].plot([r['second']+.5 for r in v],[r['input_dbfs'] for r in v],color='#88919a',label='Sent scene input',alpha=.65,lw=1)
axes[0].set_title('Café +6 / −20 dB: real QNX AI + DSP output, one-second RMS');axes[0].set_xlim(0,60);axes[0].set_ylim(-55,0)
for name,color,label in [('real-kills','#7355b5','20 actual SIGKILLs / replacements'),('real-normal','#a5b9bd','No injected faults')]:
    v=levels[name];axes[1].plot([r['second']+.5 for r in v],[r['output_dbfs'] for r in v],color=color,label=label,lw=1.6)
axes[1].set_title('Normal fitting: crash run retains output level');axes[1].set_xlim(0,60);axes[1].set_ylim(-55,0)
for name,color,label in [('real-loud','#c04b53','+40 dB AI attack'),('real-siren','#308d4b','Injected siren'),('real-storm','#437baf','CPU storm on AI cores1–3')]:
    v=levels[name];axes[2].plot([r['second']+.5 for r in v],[r['output_dbfs'] for r in v],color=color,label=label,lw=1.7)
axes[2].set_title('Fault captures: actual returned audio, including recovery');axes[2].set_xlim(0,15);axes[2].set_ylim(-65,0)
for ax in axes:ax.grid(alpha=.18);ax.set_ylabel('RMS (dBFS)');ax.set_xlabel('Captured audio time (s)');ax.legend(loc='lower left',fontsize=9,ncol=2)
fig.suptitle('Earshot application measurements · simulated scene · no playback',fontsize=13)
fig.savefig(ROOT/'qnx/screens/output-rms-pre-retune.png',dpi=160)
print(json.dumps(summary,indent=2))
