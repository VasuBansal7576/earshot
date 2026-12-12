"""Downstream audio test with fresh generated events. No access to the frozen holdout."""
from pathlib import Path
from detector_identity import identity
import argparse, ctypes as ct, csv, hashlib, json, os, subprocess, sys
import numpy as np
import soundfile as sf
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT/'world'))
from synth import synthesize_siren,synthesize_smoke_alarm_t3,synthesize_co_alarm_t4,apply_doppler
args=argparse.ArgumentParser(description=__doc__)
args.add_argument('seed',type=int)
args.add_argument('--unity',action='store_true',help='same limiter without extra warning gain')
args.add_argument('--output',type=Path,default=ROOT/'docs/evidence/field')
opt=args.parse_args()
seed=opt.seed
E=opt.output/(str(seed)+('-unity' if opt.unity else ''))
E.mkdir(exist_ok=True,parents=True)
dll=ROOT/'core/out'/('route-unity.dylib' if opt.unity else 'route.dylib')
dll.parent.mkdir(exist_ok=True)
flags=['-DES_CUE_GAIN_DB=0'] if opt.unity else []
audio_hash=hashlib.sha256()
modules='safety limiter fit ladder mixer pipeline'.split()
subprocess.run(['clang','-O3','-shared',*flags,'tests/alarm_route.c','qnx/src/extended_adapter.c',
                *['core/'+k+'.c' for k in modules],'-o',dll],check=True)
route=ct.CDLL(str(dll)).route
route.argtypes=[ct.c_void_p]*3+[ct.c_int]
route.restype=None
source=identity()
bg=[]
for d in sorted((ROOT/'world/out/eval').glob('scene_*')):
    if any((d/'stems'/f).exists() for f in ['co_alarm_t4.wav','siren_passing.wav','smoke_alarm_t3.wav','car_horn.wav']):continue
    bg.append((d.name,sf.read(d/'mix_binaural.wav')[0]))
assert bg
rng=np.random.default_rng(seed)
rate=16000
n=96*1667
def level(x,y,mask):
    a,b=x[mask].astype(float),y[mask].astype(float)
    return float(10*np.log10((1e-18+(b*b).sum())/(1e-18+(a*a).sum())))
def scene(kind,snr):
    name,room=bg[rng.integers(len(bg))]
    offset=rng.integers(len(room))
    x=np.resize(np.roll(room,offset,axis=0),(n,2))
    onset=int(rng.uniform(.40,.88)*rate)
    seconds=(n-onset)/rate
    if kind=='T3':mono=synthesize_smoke_alarm_t3(seconds,rng)
    elif kind=='T4':mono=synthesize_co_alarm_t4(seconds,rng)
    else:
        wave=synthesize_siren(kind,seconds,rng)
        dist=np.hypot(rng.uniform(4,12),rng.uniform(8,24)*(np.arange(len(wave))/rate-seconds/2))
        mono=apply_doppler(wave,dist)
    event=np.zeros_like(x)
    delay=rng.integers(-8,9)
    for k in range(2):
        start=onset+max(0,delay if k else -delay)
        size=min(len(mono),n-start)
        event[start:start+size,k]=mono[:size]*(rng.uniform(.6,1.5) if k else 1.)
    audible=np.max(abs(event),axis=1)>.04*np.max(abs(event))
    event*=10**(snr/20)*np.sqrt(np.mean(x[audible]**2)/np.mean(event[audible]**2))
    mix=np.ascontiguousarray(x+event,dtype=np.float32)
    audio_hash.update(mix)
    return name,mix,onset,audible,event
def trial(kind,snr):
    name,mix,onset,audible,event=scene(kind,snr)
    out=np.zeros_like(mix)
    classes=np.zeros(n//96,'i')
    route(mix.ctypes.data,out.ctypes.data,classes.ctypes.data,len(classes))
    assert np.isfinite(out).all()
    wanted={'T3':2,'T4':3}.get(kind,1)
    rises=np.flatnonzero((classes==wanted)&(np.r_[0,classes[:-1]]!=wanted)&((np.arange(len(classes))+1)*96>onset))
    # Compare digital room RMS over the entire active event and the sustained
    # bypass after one crossfade, excluding the 64-sample fixed alignment.
    stable=np.repeat((classes==wanted)&(np.r_[0,classes[:-1]]==wanted),96)[64:] & audible[:-64]
    full=level(mix[:-64],out[64:],audible[:-64])
    held=level(mix[:-64],out[64:],stable) if stable.any() else None
    opened=np.flatnonzero((classes>0)&((np.arange(len(classes))+1)*96>onset))
    input_rms=float(np.sqrt(np.mean(mix[:-64][audible[:-64]].astype(float)**2)))
    # A louder room can mask an absent warning. Independently project the
    # time-aligned waveform onto the known stereo warning and count the
    # fraction of clean cue energy that falls in the open lane. The latter
    # includes the crossfade, so also report a strictly settled fraction.
    x,y,z=mix[:-64].astype(float),out[64:].astype(float),event[:-64]
    focus=audible[:-64]
    signal=z*z
    lane=classes!=0
    active=np.repeat(lane,96)[64:]
    settled=np.repeat(lane & np.r_[False,lane[:-1]],96)[64:]
    denom=signal.sum()
    before=float((x*z).sum())
    after=float((y*z).sum())
    assert before>0 and denom>0
    db=20*np.log10(max(1e-12,after/before))
    first_sample=int(np.flatnonzero(focus)[0])
    first_fifth=slice(first_sample,first_sample+1600)
    covered=float((signal*active[:,None]).sum()/denom)
    first_energy=float(signal[first_fifth].sum())
    first_coverage=float((signal[first_fifth]*settled[first_fifth,None]).sum()/first_energy)
    return dict(input_rms=input_rms,first_open_ms=float(((opened[0]+1)*96-onset)/16) if len(opened) else None,kind=kind,snr_db=snr,room=name,first_ms=float(((rises[0]+1)*96-onset)/16) if len(rises) else None,
                active_delta_db=full,steady_delta_db=held,peak=float(np.max(abs(out))),
                left_db=level(x[:,0],y[:,0],focus),right_db=level(x[:,1],y[:,1],focus),
                matched_warning_db=float(db),open_fraction=covered,
                settled_fraction=float((signal*settled[:,None]).sum()/denom),
                first_100ms_settled_fraction=first_coverage)
rows=[]
with (E/'alarm_route.csv').open('w') as f:
    for kind in ['wail','yelp','hilo','T3','T4']:
        for snr in np.linspace(-10,10,100):
            r=trial(kind,snr)
            if not rows:
                writer=csv.DictWriter(f,lineterminator="\n",fieldnames=r.keys())
                writer.writeheader()
            rows.append(r)
            writer.writerow(r)
        f.flush()
        print(kind,len(rows),flush=True)
lat=[r['first_ms'] for r in rows if r['first_ms'] is not None]
assert source==identity()
result=dict(source=source,opened=sum(r['first_open_ms'] is not None for r in rows),seed=seed,events=len(rows),detected=len(lat),latency_ms_p50_p99_max=np.percentile(lat,[50,99,100]).tolist(),
            peak=max(r['peak'] for r in rows))
result['input_sha256']=audio_hash.hexdigest()
result['flags']=flags
result['backgrounds']=len(bg)
result['first_open_ms_p50_p99_max']=np.percentile(
    [r['first_open_ms'] for r in rows if r['first_open_ms'] is not None],[50,99,100]).tolist()
for name in ['active_delta_db','steady_delta_db','left_db','right_db','matched_warning_db']:
    values=[r[name] for r in rows if r[name] is not None]
    result[name]=dict(n=len(values),at_least_input=sum(v>=-1e-6 for v in values),
                      min_median_max=np.percentile(values,[0,50,100]).tolist())
for name in ['open_fraction','settled_fraction','first_100ms_settled_fraction']:
    result[name+'_min_p01_median_max']=np.percentile([r[name] for r in rows],[0,1,50,100]).tolist()
result['both_ears_at_input']=sum(min(r['left_db'],r['right_db'])>=-1e-6 for r in rows)
result['joint_detection_and_level']=sum(r['first_ms'] is not None and r['active_delta_db']>=-1e-6 for r in rows)
result['csv_sha256']=hashlib.sha256((E/'alarm_route.csv').read_bytes()).hexdigest()
(E/'alarm_route.json').write_text(json.dumps(result,indent=2)+'\n')
print({k:v for k,v in result.items() if k!='source'})
