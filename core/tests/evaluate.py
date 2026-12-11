"""Deterministic host validation; reads sibling assets, writes ONLY core/out.
The real eval backgrounds are reused when concatenated to one hour. The 500
added events are synthetic and are not a held-out detector generalization test.
"""
from __future__ import annotations
import argparse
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
OUT=HERE/'out'
OUT.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('world_synth',ROOT/'world/synth.py')
synth=importlib.util.module_from_spec(spec)
# Prevent imports from creating bytecode in another agent's directory.
sys.dont_write_bytecode=True
spec.loader.exec_module(synth)
lib=C.CDLL(str(OUT/'eval_bridge.dylib'))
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
parser.add_argument('--verify-freeze',type=Path)
args=parser.parse_args()
if args.verify_freeze:
    frozen=json.loads(args.verify_freeze.read_text())
    for relative,expected in frozen['files'].items():
        assert digest(ROOT/relative)==expected, f'Frozen file changed: {relative}'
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
    if (number+1)%100==0:print(f'safety events processed={number+1}/500',flush=True)
lat=[e['latency_s'] for e in events if e['latency_s'] is not None]
any_detected=sum(e['any_danger_latency_s'] is not None for e in events)
summary={'events':500,'detected_correct_class':len(lat),'detection_rate':len(lat)/500,'any_danger_detected':any_detected,'p50_latency_s_detected_only':float(np.quantile(lat,.5)) if lat else None,'p99_latency_s_detected_only':float(np.quantile(lat,.99)) if lat else None,'false_alarms_per_hour':false_events,'false_active_s':active_blocks*.006,'background_unique_duration_s':sum(len(x)/16000 for _,_,x in scenes),'alarm_free_scene_count':len(scenes),'excluded_danger_scene_count':len(excluded),'classes':{}}
for kind in kinds:
    subset=[e for e in events if e['class']==kind];det=[e['latency_s'] for e in subset if e['latency_s'] is not None]
    summary['classes'][kind]={'events':100,'detected':len(det),'rate':len(det)/100,'p50_latency_s':float(np.quantile(det,.5)) if det else None,'p99_latency_s':float(np.quantile(det,.99)) if det else None}
print('safety summary '+json.dumps(summary,sort_keys=True),flush=True)
record={'seed':seed,'tag':args.tag,'scene_root':str(args.scene_root),'summary':summary,'events':events,'alarm_free_scenes':[entry for _,entry,_ in scenes],'excluded':excluded,'one_hour_order':order,'false_episodes':false_log,'bridge_sha256':digest(OUT/'eval_bridge.dylib'),'freeze_sha256':digest(args.verify_freeze) if args.verify_freeze else None}
(OUT/(args.tag+'_safety_events.json')).write_text(json.dumps(record,indent=2)+'\n')
if args.tag=='development':(OUT/'safety_events.json').write_text(json.dumps(record,indent=2)+'\n')
if args.verify_freeze:
    for relative,expected in frozen['files'].items():
        assert digest(ROOT/relative)==expected, f'Frozen source changed during measurement: {relative}'
if args.safety_only:
    print(f'safety evaluation {args.tag} complete elapsed_s={time.monotonic()-start:.3f}',flush=True)
    raise SystemExit(0)
# Read both analytic JSON and every original NPZ filter, at its actual 44.1 kHz.
reference_path=ROOT/'hearing/nalr_gains.json'
reference=json.loads(reference_path.read_text());fixtures=np.load(ROOT/'hearing/nalr_fir.npz')
fit_results=[];fixture_error=0
for name,profile in reference['profiles'].items():
    for ear,data in profile.items():
        hl=np.array(data['hl_db_at_bands'],np.float64);g=np.zeros(6);response=np.zeros(6);taps=np.zeros(221)
        lib.eval_fit_gains(hl,g,response,taps)
        analytic=np.array(data['insertion_gain_db']);formula_error=float(np.max(np.abs(g-analytic)));response_error=float(np.max(np.abs(response-analytic)))
        assert formula_error<.001 and response_error<.5
        original=np.ascontiguousarray(fixtures[f'{name}_{ear}'],dtype=np.float64)
        _,h=signal.freqz(original,worN=np.array(reference['bands_hz']),fs=reference['sample_rate'])
        saved_response=20*np.log10(np.maximum(np.abs(h),1e-30));saved_error=float(np.max(np.abs(saved_response-np.array(data['fir_measured_gain_db']))))
        assert saved_error<.001
        # Exercise the C FIR engine with ORIGINAL taps against scipy convolution.
        x=rng.uniform(-.02,.02,size=(96*30,2)).astype(np.float32);y=np.empty_like(x)
        lib.eval_fir_fixture(original,x,len(x)//96,y)
        target=np.stack([signal.lfilter(original,[1],x[:,e]) for e in range(2)],axis=1)
        err=float(np.max(np.abs(y-target)));fixture_error=max(fixture_error,err);assert err<1e-6
        fit_results.append({'profile':name,'ear':ear,'formula_error_db':formula_error,'live_FIR_16k_response_error_db':response_error,'fixture_44k_saved_response_error_db':saved_error,'original_taps_convolution_max_error':err})
print(f'fit reference PASS profiles_ears={len(fit_results)} max_formula_db={max(x["formula_error_db"] for x in fit_results):.9f} max_live_FIR_db={max(x["live_FIR_16k_response_error_db"] for x in fit_results):.9f} original_NPZ_convolution_max_error={fixture_error:.3g}',flush=True)
# Steady-state input/output compression curves at centers of all four bands.
curves=[];zero=np.zeros(6)
for hz in [250,900,2500,6000]:
    for db in [-60,-45,-30,-15,-3]:
        t=np.arange(16000*2)/16000;x=padded(np.repeat((10**(db/20)*np.sin(2*np.pi*hz*t))[:,None],2,axis=1).astype(np.float32));dry=np.empty_like(x);wet=np.empty_like(x)
        lib.eval_fit_audio(zero,zero,x,len(x)//96,0,dry);lib.eval_fit_audio(zero,zero,x,len(x)//96,1,wet)
        a=float(20*np.log10(np.sqrt(np.mean(dry[-8000:].astype(np.float64)**2))));b=float(20*np.log10(np.sqrt(np.mean(wet[-8000:].astype(np.float64)**2))))
        curves.append({'hz':hz,'input_peak_dbfs':db,'uncompressed_rms_dbfs':a,'compressed_rms_dbfs':b,'change_db':b-a})
# Meaningful compressor check: high-level tones receive more attenuation than low-level ones.
for hz in [250,900,2500,6000]:
    c=[r for r in curves if r['hz']==hz];assert c[-1]['change_db']<c[0]['change_db']-3
(OUT/'fit_results.json').write_text(json.dumps({'reference_json_sha256':digest(reference_path),'reference_npz_sha256':digest(ROOT/'hearing/nalr_fir.npz'),'checks':fit_results,'compression_curves':curves},indent=2)+'\n')
print('compressor PASS steady_state_curves=20 high_level_attenuation_increases=4/4',flush=True)
# RAW-only full pipeline, default fit bypass and unity mixer. Preserve 64-sample
# startup delay. Pad final incomplete block, then write original duration +64.
source=ROOT/'world/out/talk_with_friend/mix_binaural.wav';original=read(source);x=padded(np.pad(original,((0,64),(0,0))));out=np.empty_like(x);stats=np.zeros(3)
lib.eval_pipeline_raw(x,len(x)//96,out,stats);out=out[:len(original)+64]
sf.write(OUT/'talk_with_friend_raw_pipeline.wav',out,16000,subtype='FLOAT')
expected=np.pad(original,((64,0),(0,0)));error=float(np.max(np.abs(out-expected)))
assert np.isfinite(out).all() and np.max(np.abs(out))<=10**(-6/20)
print(f'pipeline RAW WAV frames={len(out)} peak={stats[0]:.9f} faults={int(stats[1])} delayed_raw_max_error={error:.9g} file=out/talk_with_friend_raw_pipeline.wav',flush=True)
(OUT/'pipeline_results.json').write_text(json.dumps({'source':str(source.relative_to(ROOT)),'source_sha256':digest(source),'output_sha256':digest(OUT/'talk_with_friend_raw_pipeline.wav'),'frames':len(out),'delay_samples':64,'peak':stats[0],'faults':int(stats[1]),'delayed_raw_max_error':error},indent=2)+'\n')
print(f'evaluation complete elapsed_s={time.monotonic()-start:.3f} safety_acceptance_99pct={"PASS" if len(lat)>=495 else "FAIL"}',flush=True)

assert len(lat)>=495, "Safety event detection is below the specified 99% acceptance threshold"
