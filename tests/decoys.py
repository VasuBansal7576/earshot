"""Fresh mixes. No frozen holdout files. Carry state across the full hour."""
from pathlib import Path
from detector_identity import identity
import sys,ctypes as ct,json,hashlib,subprocess
import numpy as np
import soundfile as sf
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'world'))
from synth import synthesize_music
E=ROOT/'docs/evidence/field'
E.mkdir(parents=True,exist_ok=True)
dll=ROOT/'core/out/decoys.dylib'
dll.parent.mkdir(exist_ok=True)
subprocess.run(['clang','-O3','-shared','qnx/src/extended_adapter.c',
                *['core/'+k+'.c' for k in 'safety limiter fit ladder mixer pipeline'.split()],'-o',dll],cwd=ROOT,check=True)
lib=ct.CDLL(str(dll))
lib.safety_process.argtypes=[ct.c_void_p]
source=identity()
rate=16000
rng=np.random.default_rng(int(sys.argv[1]))
rooms=[]
for d in sorted((ROOT/'world/out/eval').glob('scene_*')):
    if any((d/'stems'/f).exists() for f in ['co_alarm_t4.wav','siren_passing.wav','smoke_alarm_t3.wav','car_horn.wav']):continue
    rooms.append(sf.read(d/'mix_binaural.wav',always_2d=True)[0])
birds,sr=sf.read(next((ROOT/'world/assets/freesound').glob('birds*.wav')),always_2d=True)
assert sr==rate
t=np.arange(6*rate)/rate
def negative(i):
    x=np.roll(rooms[rng.integers(len(rooms))],rng.integers(len(t)),axis=0)
    if i%5==0: y=synthesize_music(6,rng)
    if i%5==1:
        pos=rng.integers(len(birds))
        y=np.resize(np.roll(birds.mean(1),pos),len(t))
    if i%5==2:
        # Two short whistled notes with vibrato and gaps.
        f=rng.uniform(800,2200)+rng.uniform(4,25)*np.sin(2*np.pi*5*t)
        y=np.sin(2*np.pi*np.cumsum(f)/rate)*np.maximum(0,np.sin(np.pi*t))**2
    if i%5==3:
        # A steady kettle-like whistle above broadband steam.
        y=np.sin(2*np.pi*rng.uniform(1750,2650)*t)+rng.normal(0,.25,len(t))
        y*=np.clip(t-1,0,1)*np.clip(5-t,0,1)
    if i%5==4:return x
    return x+y[:,None]*np.std(x)*10**(rng.uniform(-10,10)/20)/max(np.std(y),1e-7)
def run():
    lib.safety_init()
    last=active=0;events=[];h=hashlib.sha256()
    for i in range(600):
        raw=np.ascontiguousarray(negative(i),dtype='float32')
        assert raw.shape==(96000,2)
        h.update(raw)
        for j in range(1000):
            current=lib.safety_process(raw.ctypes.data+j*192*4)
            if current and not last:events.append([i,j,current])
            active+=int(bool(current))
            last=current
    assert source==identity()
    record=dict(source=source,seconds=3600,seed=int(sys.argv[1]),sha256=h.hexdigest(),backgrounds=len(rooms),active_blocks=active,
                false_alarms_per_hour=len(events),events=events)
    print(record['seconds'], 'seconds,', len(events), 'episodes')
    (E/('negative-'+sys.argv[1]+'.json')).write_text(json.dumps(record,indent=2)+'\n')
run()
