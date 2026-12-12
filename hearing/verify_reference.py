"""Check the streaming reference path against PyClarity at Earshot's rate."""
import ctypes as ct
from importlib.metadata import version
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.signal import lfilter
from clarity.enhancer.multiband_compressor import MultibandCompressor
from clarity.enhancer.nalr import NALR
from clarity.utils.audiogram import Audiogram

ROOT = Path(__file__).resolve().parents[1]
RATE = 16000
BANDS = np.array([250, 500, 1000, 2000, 4000, 6000])
SETTINGS = dict(library=version('pyclarity'), rate=RATE, crossovers=[500,1500,4000],
                attack_ms=10, release_ms=100, threshold_db=-30, ratio=2, bands=BANDS.tolist())
PROFILES = ('mild','moderate','sloping_hf')


def inputs():
    profiles = json.loads((ROOT/'hearing/nalr_gains.json').read_text())['profiles']
    for key in PROFILES:
        ears = [profiles[key][ear] for ear in ('left','right')]
        yield (key, np.array([e['hl_db_at_bands'] for e in ears],dtype='<f8'),
               np.array([e['insertion_gain_db'] for e in ears]))


def reference(x, hl):
    # The old gain table's FIR measurements were taken at 44.1 kHz.
    # Rebuild directly from its audiograms for the actual 16 kHz path.
    nalr = NALR(nfir=220, sample_rate=RATE)
    taps = np.array([nalr.build(Audiogram(levels=levels,frequencies=BANDS))[0] for levels in hl])
    equalized = np.array([lfilter(f, [1.], x[:,i]) for i,f in enumerate(taps)])
    compressor = MultibandCompressor(crossover_frequencies=SETTINGS['crossovers'], sample_rate=RATE)
    compressor.set_compressors(attack=[10]*4, release=[100]*4, threshold=[-30]*4, ratio=[2]*4,
                               makeup_gain=[0.]*4, knee_width=[0.]*4)
    return taps, np.asarray(compressor(equalized)).T


def main():
    dll = ROOT/'core/out/clarity.dylib'
    dll.parent.mkdir(exist_ok=True)
    subprocess.run(['clang','-O2','-std=c11','-shared','tests/clarity.c','core/fit.c','-o',dll],
                   cwd=ROOT,check=True)
    run = ct.CDLL(str(dll)).fitted
    run.argtypes = [ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_void_p,ct.c_void_p]
    run.restype = None
    n = 96*120
    t = np.arange(n)/RATE
    signal = np.concatenate([np.sin(2*np.pi*f*t)*np.repeat([.001,.01,.18],n//3) for f in BANDS])
    x = np.ascontiguousarray(np.stack([signal,signal*.6],axis=1),np.float32)
    report = dict(**SETTINGS,profiles={})

    def power(a):
        return np.mean(a.astype(float).reshape(6,3,n//3,2)**2,axis=2)

    for key,hl,_ in inputs():
        taps = np.zeros((2,221))
        y = np.zeros_like(x)
        run(hl.ctypes.data,x.ctypes.data,len(x)//96,y.ctypes.data,taps.ctypes.data)
        ref,target = reference(x,hl)
        assert target.shape == y.shape and np.isfinite(y).all()
        difference = 10*np.log10(power(y)/power(target))
        metrics = dict(fir_max_abs=float(np.max(abs(taps-ref))),worst_db=float(np.max(abs(difference))),
                       per_band_worst_db=np.max(abs(difference),axis=(1,2)).tolist(),
                       sample_max_abs=float(np.max(abs(target-y))))
        report['profiles'][key] = metrics
        print(key,metrics['fir_max_abs'],metrics['worst_db'],flush=True)
    assert len(report['profiles']) == 3
    (ROOT/'docs/evidence/field/clarity.json').write_text(json.dumps(report,indent=2)+'\n')
    assert all(r['worst_db']<=.1 and r['fir_max_abs']<1e-6 for r in report['profiles'].values())


if __name__=='__main__':
    main()
