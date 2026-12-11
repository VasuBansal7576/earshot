"""Deterministic host validation; reads sibling assets, writes ONLY core/out.
The real eval backgrounds are reused when concatenated to one hour. The 500
added events are synthetic and are not a held-out detector generalization test.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import ctypes as C
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import sys
import time
import numpy as np
import soundfile as sf
from scipy import signal

HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parent
OUT=HERE/'out'/'safety90'
OUT.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('world_synth',ROOT/'world/synth.py')
synth=importlib.util.module_from_spec(spec)
# Prevent imports from creating bytecode in another agent's directory.
sys.dont_write_bytecode=True
spec.loader.exec_module(synth)
lib=C.CDLL(str(HERE/'out/eval_bridge.dylib'))
F=np.ctypeslib.ndpointer(dtype=np.float32,flags='C_CONTIGUOUS')
D=np.ctypeslib.ndpointer(dtype=np.float64,flags='C_CONTIGUOUS')
I=np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS')
lib.eval_safety.argtypes=[F,C.c_int,I,I]
lib.eval_safety_modes.argtypes=[F,C.c_int,I,I,I,I]
lib.eval_safety_modes.restype=None
lib.eval_fit_gains.argtypes=[D,D,D,D]
lib.eval_fir_fixture.argtypes=[D,F,C.c_int,F]
lib.eval_fit_audio.argtypes=[D,D,F,C.c_int,C.c_int,F]
lib.eval_pipeline_raw.argtypes=[F,C.c_int,F,D]
for name in ['eval_reset','eval_safety','eval_fit_gains','eval_fir_fixture','eval_fit_audio','eval_pipeline_raw']:
    getattr(lib,name).restype=None

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    x,sr=sf.read(path,dtype='float32',always_2d=True)
    assert sr==16000 and x.shape[1]==2,(path,sr,x.shape)
    return np.ascontiguousarray(x)
def padded(x):return np.ascontiguousarray(np.pad(x,((0,(-len(x))%96),(0,0))),dtype=np.float32)
def detect(x,reset=True,return_modes=False):
    x=padded(x)
    if reset:lib.eval_reset()
    n=len(x)//96;classes=np.zeros(n,dtype=np.int32);active=np.zeros(n,dtype=np.int32)
    if return_modes:
        provisional=active.copy();confirmed=active.copy()
        lib.eval_safety_modes(x,n,classes,active,provisional,confirmed)
        return classes,active,provisional,confirmed
    lib.eval_safety(x,n,classes,active)
    return classes,active

parser=argparse.ArgumentParser()
parser.add_argument('--seed',type=int,default=20261211)
parser.add_argument('--scene-root',type=Path,default=ROOT/'world/out/eval')
parser.add_argument('--tag',default='development')
parser.add_argument('--safety-only',action='store_true')
parser.add_argument('--background-only',action='store_true')
parser.add_argument('--final-heldout',action='store_true')
args=parser.parse_args()
protocol_path=HERE/'validation/safety90/protocol.json'
protocol=json.loads(protocol_path.read_text())
def within_timebox():
    assert datetime.now(timezone.utc)<datetime.fromisoformat(protocol['deadline_utc']),'90-minute timebox expired'
within_timebox()
freeze_path=HERE/'validation/safety90/final_freeze.json'
if args.final_heldout:
    assert protocol['heldout_scores_used']==0,'Held-out scoring already consumed; never rescore or retune'
    frozen=json.loads(freeze_path.read_text())
    for relative,expected in frozen['files'].items():assert digest(ROOT/relative)==expected,f'Frozen file changed: {relative}'
    protocol['heldout_scores_used']=1;protocol['heldout_started_utc']=datetime.now(timezone.utc).isoformat()
    protocol['candidate_freeze_sha256']=digest(freeze_path)
    protocol_path.write_text(json.dumps(protocol,indent=2)+'\n')
    args.scene_root=HERE/'out/heldout_scenes';args.seed=20360107;args.tag='final_heldout'
else:
    assert 'heldout' not in str(args.scene_root).lower(),'Held-out forbidden during tuning'
    assert not freeze_path.exists(),'Thresholds frozen; no further tuning or development scoring'

start=time.monotonic()
seed=args.seed
rng=np.random.default_rng(seed)
# Exclude by structured source metadata, including generator strings and IDs.
scenes=[];excluded=[]
for p in sorted(args.scene_root.glob('*/scene.json')):
    j=json.loads(p.read_text())
    danger=any(any(tag in json.dumps(s).lower() for tag in ['siren','alarm','danger_','car_horn']) for s in j['sources'])
    entry={'scene':j['scene_id'],'metadata_sha256':digest(p),'wav_sha256':digest(p.parent/'mix_binaural.wav')}
    if danger:excluded.append(entry)
    else:scenes.append((p,entry,read(p.parent/'mix_binaural.wav')))
assert scenes,'No alarm-free eval scene backgrounds'
print(f'evaluation backgrounds alarm_free={len(scenes)} excluded_danger={len(excluded)}',flush=True)
# Exactly one hour of concatenated source scenes, carrying detector state across
# boundaries. No fades hide concatenation transients. Pool is explicitly reused.
remaining=16000*3600
lib.eval_reset();false_events=0;active_blocks=0;last=0;order=[];false_log=[];processed_frames=0
index=0
while remaining:
    p,entry,x=scenes[index%len(scenes)];x=x[:remaining];classes,active=detect(x,False)
    rises=np.flatnonzero(np.diff(np.r_[last,active])==1)
    false_log.extend({'time_s':processed_frames/16000+(int(b)+1)*.006,'scene':entry['scene'],'class':int(classes[b])} for b in rises)
    false_events+=len(rises);last=int(active[-1]);active_blocks+=int(active.sum());processed_frames+=len(x)
    order.append({'scene':entry['scene'],'frames':len(x)})
    remaining-=len(x);index+=1
print(f'safety background duration_s=3600 false_events={false_events} false_alarms_per_hour={false_events:.3f} active_s={active_blocks*.006:.3f}',flush=True)
if args.background_only:
    (OUT/(args.tag+'_backgrounds.json')).write_text(json.dumps({'tag':args.tag,'duration_s':3600,'false_alarms_per_hour':false_events,'false_active_s':active_blocks*.006,'false_episodes':false_log,'scenes':[entry for _,entry,_ in scenes]},indent=2)+'\n')
    raise SystemExit(0)
# Balanced five classes, evenly spaced levels per class, randomized ordering.
# 100/class; SNR measured over active mono event vs corresponding stereo mix RMS,
# then event is independently level/delay panned to avoid diotic-only testing.
kinds=['wail','yelp','hilo','T3','T4']
configs=[(kind,float(snr)) for kind in kinds for snr in np.linspace(-10,10,100)]
rng.shuffle(configs)
events=[]
for number,(kind,snr) in enumerate(configs):
    p,entry,background=scenes[int(rng.integers(len(scenes)))];duration=10.0;onset=float(rng.uniform(.35,.85));frames=int(duration*16000)
    offset=int(rng.integers(len(background)));bg=np.ascontiguousarray(np.resize(np.roll(background,-offset,axis=0),(frames,2)),dtype=np.float32)
    local_seed=int(rng.integers(2**32));event_rng=np.random.default_rng(local_seed)
    seconds=duration-onset
    if kind in ['wail','yelp','hilo']:
        mono=synth.synthesize_siren(kind,seconds,event_rng)
        # Physical pass-by: approaching then receding, velocity bounded by
        # randomized traversal and closest distance, from world generator.
        closest=float(event_rng.uniform(4,12));speed=float(event_rng.uniform(8,24));tt=np.arange(len(mono))/16000
        distances=np.sqrt(closest**2+(speed*(tt-seconds*.5))**2)
        mono=synth.apply_doppler(mono,distances)
    elif kind=='T3':mono=synth.synthesize_smoke_alarm_t3(seconds,event_rng)
    else:mono=synth.synthesize_co_alarm_t4(seconds,event_rng)
    event=np.zeros((frames,2),np.float32);at=round(onset*16000)
    delay=int(event_rng.integers(-8,9));ear_gain=10**(float(event_rng.uniform(-6,6))/20)
    for ear in range(2):
        idx=at+(max(delay,0) if ear else max(-delay,0));n=min(len(mono),frames-idx)
        event[idx:idx+n,ear]=mono[:n]*(ear_gain if ear else 1)
    active=np.max(np.abs(event),axis=1)>max(1e-8,float(np.max(np.abs(event)))*.04)
    erms=np.sqrt(np.mean(event[active].astype(np.float64)**2));brms=np.sqrt(np.mean(bg[active].astype(np.float64)**2))
    event*=brms/erms*10**(snr/20)
    measured=10*np.log10(np.mean(event[active].astype(np.float64)**2)/np.mean(bg[active].astype(np.float64)**2))
    mixed=np.ascontiguousarray(bg+event,dtype=np.float32)
    classes,flags,provisional,confirmed=detect(mixed,return_modes=True);wanted=1 if kind in ['wail','yelp','hilo'] else (2 if kind=='T3' else 3)
    times=(np.arange(len(classes))+1)*.006
    # Pre-onset false positives do not count as successful detections. Require a
    # new activation of the intended class after onset and record generic separately.
    changes=(classes!=np.r_[0,classes[:-1]])
    matches=np.flatnonzero((classes==wanted)&changes&(times>=onset))
    anyhit=np.flatnonzero((classes>0)&changes&(times>=onset))
    latency=float(times[matches[0]]-onset) if len(matches) else None
    events.append({'number':number,'class':kind,'snr_db':snr,'measured_active_snr_db':float(measured),'seed':local_seed,'background':entry['scene'],'background_frame_offset':offset,'onset_s':onset,'latency_s':latency,'any_danger_latency_s':float(times[anyhit[0]]-onset) if len(anyhit) else None,'pre_onset_active':bool(np.any(flags[times<onset])),'initial_provisional':bool(provisional[matches[0]]) if len(matches) else None,'confirmation_latency_s':float(times[np.flatnonzero((confirmed==wanted)&(times>=onset))[0]]-onset) if np.any((confirmed==wanted)&(times>=onset)) else None})
    within_timebox()
    if (number+1)%100==0:print(f'safety events processed={number+1}/500',flush=True)
lat=[e['latency_s'] for e in events if e['latency_s'] is not None]
any_detected=sum(e['any_danger_latency_s'] is not None for e in events)
summary={'events':500,'detected_correct_class':len(lat),'detection_rate':len(lat)/500,'any_danger_detected':any_detected,'p50_latency_s_detected_only':float(np.quantile(lat,.5)) if lat else None,'p99_latency_s_detected_only':float(np.quantile(lat,.99)) if lat else None,'false_alarms_per_hour':false_events,'false_active_s':active_blocks*.006,'background_unique_duration_s':sum(len(x)/16000 for _,_,x in scenes),'alarm_free_scene_count':len(scenes),'excluded_danger_scene_count':len(excluded),'classes':{}}
for kind in kinds:
    subset=[e for e in events if e['class']==kind];det=[e['latency_s'] for e in subset if e['latency_s'] is not None]
    summary['classes'][kind]={'events':100,'detected':len(det),'rate':len(det)/100,'p50_latency_s':float(np.quantile(det,.5)) if det else None,'p99_latency_s':float(np.quantile(det,.99)) if det else None}
print('safety summary '+json.dumps(summary,sort_keys=True),flush=True)
record={'seed':seed,'tag':args.tag,'scene_root':str(args.scene_root),'summary':summary,'events':events,'alarm_free_scenes':[entry for _,entry,_ in scenes],'excluded':excluded,'one_hour_order':order,'false_episodes':false_log,'bridge_sha256':digest(HERE/'out/eval_bridge.dylib'),'freeze_sha256':digest(freeze_path) if args.final_heldout else None}
(OUT/(args.tag+'_safety_events.json')).write_text(json.dumps(record,indent=2)+'\n')

if args.final_heldout:
    for relative,expected in frozen['files'].items():assert digest(ROOT/relative)==expected,f'Frozen file changed during held-out: {relative}'
    protocol['heldout_finished_utc']=datetime.now(timezone.utc).isoformat();protocol['heldout_summary']=summary
    protocol_path.write_text(json.dumps(protocol,indent=2)+'\n')
if True:
    print(f'safety evaluation {args.tag} complete elapsed_s={time.monotonic()-start:.3f}',flush=True)
    raise SystemExit(0)
