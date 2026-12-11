"""Compare the C streaming path against PyClarity's 16 kHz NAL-R and four-band processor."""
import ctypes as ct, json, subprocess
from pathlib import Path
import numpy as np
from scipy.signal import lfilter
from clarity.enhancer.multiband_compressor import MultibandCompressor
from clarity.enhancer.nalr import NALR
from clarity.utils.audiogram import Audiogram
from importlib.metadata import version
ROOT=Path(__file__).resolve().parents[1]
RATE=16000
dll=ROOT/'core/out/clarity.dylib'
subprocess.run(['clang','-O2','-std=c11','-shared','tests/clarity.c','core/fit.c','-o',dll],cwd=ROOT,check=True)
run=ct.CDLL(str(dll)).fitted
run.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p];run.restype=None
bands=np.array([250,500,1000,2000,4000,6000])
n=96*120
t=np.arange(n)/RATE
signal=np.concatenate([np.sin(2*np.pi*f*t)*np.repeat([.001,.01,.18],n//3) for f in bands])
x=np.ascontiguousarray(np.stack([signal,signal*.6],axis=1),np.float32)
report=dict(library=version('pyclarity'),rate=RATE,crossovers=[500,1500,4000],attack_ms=10,release_ms=100,
            threshold_db=-30,ratio=2,bands=bands.tolist(),profiles={})
nalr=NALR(nfir=220,sample_rate=RATE)
for key,profile in json.loads((ROOT/'hearing/nalr_gains.json').read_text())['profiles'].items():
    if key not in ['mild','moderate','sloping_hf']:continue
    hl=np.array([profile[ear]['hl_db_at_bands'] for ear in ('left','right')],float)
    taps=np.zeros((2,221))
    y=np.zeros_like(x)
    run(hl.ctypes.data,x.ctypes.data,len(x)//96,y.ctypes.data,taps.ctypes.data)
    ref=[]
    for ear,levels in enumerate(hl):
        coeff,_=nalr.build(Audiogram(levels=levels,frequencies=bands))
        ref.append(coeff)
    expected=np.array([lfilter(f,[1.],x[:,i]) for i,f in enumerate(ref)])
    processor=MultibandCompressor(crossover_frequencies=report['crossovers'],sample_rate=RATE)
    processor.set_compressors(attack=[10]*4,release=[100]*4,threshold=[-30]*4,ratio=[2]*4,makeup_gain=[0.]*4,knee_width=[0.]*4)
    target=np.asarray(processor(expected)).T
    assert target.shape==y.shape and np.isfinite(y).all()
    def power(a):return np.mean(a.astype(float).reshape(6,3,n//3,2)**2,axis=2)
    difference=10*np.log10(power(y)/power(target))
    metrics=dict(fir_max_abs=float(np.max(abs(taps-ref))),worst_db=float(np.max(abs(difference))),
                 per_band_worst_db=np.max(abs(difference),axis=(1,2)).tolist(),sample_max_abs=float(np.max(abs(target-y))))
    report['profiles'][key]=metrics
    print(key,metrics['fir_max_abs'],metrics['worst_db'],flush=True)
assert len(report['profiles'])==3
(ROOT/'docs/evidence/full/clarity.json').write_text(json.dumps(report,indent=2)+'\n')
assert all(r['worst_db']<=.1 and r['fir_max_abs']<1e-6 for r in report['profiles'].values())
