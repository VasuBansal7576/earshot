"""Verify the three reference profiles on the running QNX graph with AI active."""
import subprocess
import sys

import numpy as np
import soundfile as sf

from hearing_trial import ROOT, E, configure, guest, ready, read, save, sha, trace, verify_build
from low_delay import audio_network

D = ROOT/'bridge/out/reference-field'
SOURCE = ROOT/'site/listen/kitchen.wav'


def check(name):
    dest = D/name
    dest.mkdir(parents=True, exist_ok=True)
    guest('echo '+name+' > /dev/earshot/fit')
    before = ready()
    assert before['profile']==name and not before['tracks'] and before['preset']=='cafe'
    with (dest/'run.log').open('w') as log:
        subprocess.run([sys.executable,ROOT/'bridge/earshot_world.py','--seconds','6','--no-play',
                        '--wav',SOURCE,'--capture',dest],stdout=log,stderr=log,check=True,timeout=24)
    after = ready()
    assert after['profile']==name and after['source_blocks']-before['source_blocks']==1000
    assert all(before[k]==after[k] for k in ['invalid_input','tx_drops','trace_lost','ai_pid','small_pid'])
    records, delivered = trace(before, after, 1000)
    summary = read(dest/'summary.json')
    y, sr = sf.read(dest/'out.wav',dtype='float32')
    x, rate = sf.read(dest/'in.wav',dtype='float32')
    assert np.array_equal(x, sf.read(SOURCE,dtype='float32')[0])
    assert sr==rate==16000 and y.shape==x.shape==(96000,2) and np.isfinite(y).all()
    assert summary['received']==1000 and not summary['seq_errors'] and not summary['playback_enabled']
    peaks = np.max(abs(y.reshape(1000,192)),axis=1)
    assert 0 < float(peaks.max()) <= 10**(-6/20)
    assert np.allclose(peaks,[r['peak'] for r in delivered],rtol=1e-5,atol=1e-8)
    assert all(r['safety_ready_ns']>0 for r in delivered)
    full = sum(r['ladder']==2 for r in delivered)
    assert full > 0
    print(name, '1000 returns,', full, 'BIG, peak', float(peaks.max()), flush=True)
    return dict(profile=name, received=summary['received'], zero=int(np.count_nonzero(peaks==0)),
                peak=float(peaks.max()), main=full, held=len(records)-1000,
                guest_delacktime_ms=1, input_sha256=sha(x.tobytes()), output_sha256=sha(y.tobytes()),
                build_sha256=sha((E/'build.json').read_bytes()))


def run():
    assert not verify_build()
    ready()
    with audio_network():
        configure('normal','cafe')
        try:
            checks = [check(profile) for profile in ['ref_mild','ref_moderate','ref_sloping']]
        finally:
            configure('normal','cafe')
    save(E/'reference_guest.json',checks)


if __name__=='__main__':
    run()
