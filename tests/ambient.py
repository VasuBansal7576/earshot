"""Independent synthetic onset probe. Never reads or relabels the frozen holdout."""
import ctypes as ct,json,sys,subprocess
from pathlib import Path
import numpy as np,soundfile as sf
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'world'))
from synth import synthesize_siren,synthesize_smoke_alarm_t3,synthesize_co_alarm_t4
dll=ROOT/'core/out/ambient.dylib'
subprocess.run(['clang','-O2','-shared',ROOT/'tests/ambient.c',ROOT/'core/safety.c','-o',dll],check=True)
run=ct.CDLL(str(dll)).run_ambient
run.argtypes=[ct.c_void_p,ct.c_uint,ct.c_void_p];run.restype=None
def detect(x):
    x=np.ascontiguousarray(x,dtype='float32')
    y=np.zeros(len(x)//96,np.uint8)
    run(x.ctypes.data,len(y),y.ctypes.data)
    return y
rng=np.random.default_rng(221721)
backgrounds=[]
for d in sorted((ROOT/'world/out/eval').glob('scene_*')):
    if any((d/'stems'/f).exists() for f in ['co_alarm_t4.wav','siren_passing.wav','smoke_alarm_t3.wav','car_horn.wav']):continue
    backgrounds.append(sf.read(d/'mix_binaural.wav')[0])
report={};episodes=active=seconds=0
for x in backgrounds:
    y=detect(x)
    hold=np.convolve(y,np.ones(40))[:len(y)]>0
    episodes+=int(np.sum(np.diff(hold.astype(int),prepend=0)>0))
    active+=float(hold.sum()*.006);seconds+=len(x)/16000
report['background']=dict(seconds=seconds,episodes=episodes,open_seconds=active)
for kind in ['wail','yelp','hilo','smoke','co','low_smoke']:
    delays=[]
    for n in range(100):
        d=backgrounds[rng.integers(len(backgrounds))]
        i=rng.integers(len(d)-16000)
        x=d[i:i+16000].copy()
        if kind in ['wail','yelp','hilo']:a=synthesize_siren(kind,.6,rng)
        elif kind=='co':a=synthesize_co_alarm_t4(.6,rng)
        else:a=synthesize_smoke_alarm_t3(.6,rng,f0=520 if kind=='low_smoke' else 3100)
        level=rng.uniform(-10,10)
        a=a*(10**(level/20)*np.std(x)/max(1e-8,np.std(a)))
        x[6400:]+=a[:,None]
        y=detect(x)
        hits=np.flatnonzero(y[67:])
        delays.append((hits[0]+68)*6-400 if len(hits) else np.inf)
    finite=np.array(delays)[np.isfinite(delays)]
    report[kind]=dict(trials=100,within_50ms=int(np.sum(np.array(delays)<=50)),triggered=len(finite),
                      median_trigger_ms=float(np.median(finite)) if len(finite) else None)
print(report)
(ROOT/'docs/evidence/full/ambient.json').write_text(json.dumps(report,indent=2)+'\n')
