"""Measure both Earshot fitting modes before the limiter. Silent, no playback.

--host-test exercises the protocol and the measurement code, without updating
the published QNX data. The guest test links the exact fit object in core.a.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import secrets
import struct
import subprocess
import sys

import numpy as np

from verify_reference import ROOT, BANDS, RATE, SETTINGS, inputs, reference

sys.path.insert(0, str(ROOT/'qnx'))
from acceptance import SSH, stats
from dev_ports import DEV
from build_record import BUILD, RECORD, check

STEP = 64*96
WINDOW = 8*96
LEVELS = np.arange(-78, -5, 9)
CASES = (len(BANDS), len(LEVELS))
PROBE = ROOT/'qnx/build/fit-probe'
HOST = ROOT/'core/out/fit-object'
FIELD = ROOT/'docs/evidence/field'


def sha(b):
    return hashlib.sha256(b).hexdigest()


@contextmanager
def driver(host):
    if host:
        HOST.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','tests/fit_object.c',
                        'core/fit.c','-lm','-o',HOST], check=True, cwd=ROOT)
        yield [str(HOST)]
        return
    if check() or stats()['streaming']:
        raise RuntimeError('Use an idle QNX development guest with the measured build')
    executable = '/tmp/earshot-fit-' + secrets.token_hex(12)
    assert SSH[2] == str(DEV.ssh)
    actual = sha(subprocess.check_output(SSH+['cat /data/earshot/earshot-out'], timeout=20))
    assert actual == sha((BUILD/'earshot-out').read_bytes()) == json.loads(RECORD.read_text())['deployed']['earshot-out']
    try:
        subprocess.run(SSH+['umask 077; set -C; cat > '+executable+' && chmod 700 '+executable],
                       input=PROBE.read_bytes(), check=True, timeout=20)
        yield SSH+[executable]
    finally:
        subprocess.run(SSH+['rm -f '+executable], check=True, timeout=10)


def excitation():
    # Nine steps per band. Each step spans an integer number of periods.
    phase = BANDS[:,None,None]*np.arange(STEP)/RATE
    mono = np.sin(2*np.pi*phase) * (10**(LEVELS[None,:,None]/20))
    return np.repeat(mono.reshape(-1,1), 2, axis=1).astype('<f4')


def levels(samples):
    values = samples.reshape(*CASES, STEP, 2)[:,:, -WINDOW:,:]
    return 10*np.log10(np.mean(values.astype(float)**2,axis=2))


def measure(cmd, x, hl, prescription):
    packet = struct.pack('<I',len(x)//96) + hl.tobytes() + x.tobytes()
    reply = subprocess.check_output(cmd, input=packet, timeout=45)
    split = 2*2*221*8
    assert len(reply) == split + 2*x.nbytes
    taps = np.frombuffer(reply, dtype='<f8', count=2*2*221).reshape(2,2,221)
    audio = np.frombuffer(reply, dtype='<f4', offset=split).reshape(-1,2,96,2)
    standard, compared = (audio[:,i].reshape(-1,2) for i in range(2))
    assert np.isfinite(audio).all() and np.isfinite(taps).all()
    ref, pyclarity = reference(x, hl)
    angles = np.exp((-2j*np.pi/RATE)*np.outer(np.arange(221),BANDS))
    gains = 20*np.log10(np.abs(taps @ angles))
    error = np.abs(gains[0]-prescription)
    target = levels(pyclarity)
    result = levels(compared)
    differences = np.abs(result-target)
    default = levels(standard)
    print('Default vs target gain', float(error.max()), 'reference vs PyClarity', float(differences.max()),
          'default vs PyClarity', float(np.max(abs(default-target))), flush=True)
    assert error.max() <= .1 and np.max(abs(taps[1]-ref)) < 1e-6
    assert np.isfinite(differences).all() and differences.max() <= .1
    return dict(input_sha256=sha(packet), output_sha256=sha(reply),
                levels_db_hl=hl.tolist(), target_db=prescription.tolist(),
                default_gain_db=gains[0].tolist(), reference_gain_db=gains[1].tolist(),
                reference_fir_max_abs=float(np.max(abs(taps[1]-ref))),
                reference_sample_max_abs=float(np.max(abs(pyclarity-compared))),
                measured=dict(default=default.tolist(),reference=result.tolist(),clarity=target.tolist()),
                by_band_worst_db=differences.max(axis=(1,2)).tolist(),
                default_compressor_deviation_db=float(np.max(abs(default-target))))


def run(host):
    x = excitation()
    readout = levels(x)
    assert np.allclose(readout, LEVELS[None,:,None]-10*np.log10(2), atol=1e-6)
    report = dict(**SETTINGS, stimulus_peak_dbfs=LEVELS.tolist(), input_rms_dbfs=readout[0,:,0].tolist(),
                  samples_per_step=STEP, window_samples=WINDOW, profiles={},
                  scope='Same fitting object linked into earshot-out. Data from an offline QNX process before the output limiter. Both channels receive the same tone. No playback.',
                  layout='Output dBFS RMS over the last 48 ms at each step, indexed by frequency, input level and ear. Filter gains are indexed by ear and frequency.')
    with driver(host) as cmd:
        for name, hl, target in inputs():
            report['profiles'][name] = measure(cmd, x, hl, target)
    if host:
        print('Host harness passed. No guest data written.')
        return
    report.update(build_sha256=sha(RECORD.read_bytes()),object_sha256=sha((BUILD/'core-fit.o').read_bytes()),
                  probe_sha256=sha(PROBE.read_bytes()),source_sha256=sha((ROOT/'tests/fit_object.c').read_bytes()))
    target = FIELD/'fit_curves.json'
    tmp = target.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    os.replace(tmp,target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host-test', action='store_true')
    run(parser.parse_args().host_test)
