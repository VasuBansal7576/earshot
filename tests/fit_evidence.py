"""Recompute the compressor comparison from all 324 per-ear measurements."""
import numpy as np
from evidence import ROOT, read, require, sha


def compare(folder):
    data = read(folder/'fit_curves.json')
    require(data['build_sha256']==sha(folder/'build.json') and
            data['source_sha256']==sha(ROOT/'tests/fit_object.c') and
            data['bands']==[250,500,1000,2000,4000,6000] and data['rate']==16000 and
            data['samples_per_step']==6144 and data['window_samples']==768 and
            data['stimulus_peak_dbfs']==list(range(-78,-5,9)) and
            np.allclose(data['input_rms_dbfs'], np.arange(-78,-5,9)-10*np.log10(2), atol=1e-6) and
            set(data['profiles'])=={'mild','moderate','sloping_hf'}, 'Invalid QNX fitting experiment')
    source = read(ROOT/'hearing/nalr_gains.json')['profiles']
    ref, default, gain = [], [], []
    for profile, p in data['profiles'].items():
        require(p['target_db']==[source[profile][ear]['insertion_gain_db'] for ear in ['left','right']] and
                p['levels_db_hl']==[source[profile][ear]['hl_db_at_bands'] for ear in ['left','right']],
                'Incorrect fit inputs')
        matrices = p['measured']
        values = [np.asarray(matrices[k]) for k in ('default','reference','clarity')]
        require(all(v.shape==(6,9,2) and np.isfinite(v).all() for v in values),
                'Expected six frequencies by nine levels by two ears')
        regular, compared, target = values
        errors = abs(compared-target).max(axis=(1,2))
        difference = abs(regular-target).max()
        require(np.allclose(errors,p['by_band_worst_db'],rtol=0,atol=1e-12) and
                abs(difference-p['default_compressor_deviation_db'])<1e-9 and
                np.asarray(p['default_gain_db']).shape==(2,6) and p['reference_fir_max_abs']<1e-6,
                'Filter, level or compressor mismatch')
        gain.append(abs(np.asarray(p['default_gain_db'])-p['target_db']).max())
        ref.append(errors.max())
        default.append(difference)
    return float(max(ref)), float(max(default)), float(max(gain))
