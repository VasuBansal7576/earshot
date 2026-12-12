"""Reconstruct the 500 field trials for listening. Never run the original holdout."""
from pathlib import Path
from io import BytesIO
import ctypes as ct
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'world'), str(ROOT/'tests')]
from synth import synthesize_siren, synthesize_smoke_alarm_t3, synthesize_co_alarm_t4, apply_doppler
from evidence import FIELD, SEED, check_plan, check_route, rows, read, sha

SAMPLES = 1667*96
RATE = 16000
GAP = 4800
TARGET = ROOT / 'site/audio/warnings'
SKIP = ['co_alarm_t4.wav','siren_passing.wav','smoke_alarm_t3.wav','car_horn.wav']
TYPES = ['wail','yelp','hilo','T3','T4']


def rooms():
    sources, credits = [], {}
    for folder in sorted((ROOT / 'world/out/eval').glob('scene_*')):
        if any((folder/'stems'/name).exists() for name in SKIP):
            continue
        audio, rate = sf.read(folder/'mix_binaural.wav')
        assert rate == RATE and audio.shape == (96000,2)
        sources.append((folder.name, audio))
        meta = read(folder / 'scene.json')
        credits[folder.name] = [x['source_info'] for x in meta['sources']]
    assert len(sources) == 66
    return sources, credits


def stimulus(kind, snr, pool, rng):
    """Independent implementation of the frozen draw sequence, verified by PCM digest."""
    name, source = pool[rng.integers(len(pool))]
    bed = np.resize(np.roll(source, rng.integers(len(source)), axis=0), (SAMPLES,2))
    onset = int(rng.uniform(.40,.88)*RATE)
    length = (SAMPLES-onset)/RATE
    if kind in ('T3','T4'):
        generator = synthesize_smoke_alarm_t3 if kind=='T3' else synthesize_co_alarm_t4
        signal = generator(length,rng)
    else:
        sweep = synthesize_siren(kind,length,rng)
        t = np.arange(len(sweep))/RATE-length/2
        signal = apply_doppler(sweep,np.hypot(rng.uniform(4,12),rng.uniform(8,24)*t))
    cue = np.zeros_like(bed)
    delay = rng.integers(-8,9)
    for ch in range(2):
        i = onset + max(0,delay if ch else -delay)
        size = min(len(signal),SAMPLES-i)
        cue[i:i+size,ch] = signal[:size] * (rng.uniform(.6,1.5) if ch else 1.)
    active = np.max(abs(cue),axis=1) > .04*np.max(abs(cue))
    cue *= 10**(snr/20)*np.sqrt(np.mean(bed[active]**2)/np.mean(cue[active]**2))
    return name, np.ascontiguousarray(bed+cue,dtype='<f4'), onset, cue, active


def pair(x,y):
    # One encoding, one common gain and 300 ms of silence separating the two
    # versions. Measurements are always made on uncompressed, unscaled PCM.
    scale = min(1.0, .79/max(.001, float(abs(x).max()), float(abs(y).max())))
    pcm = np.vstack((x, np.zeros((GAP,2)), y))*scale
    fp = BytesIO()
    sf.write(fp,pcm,RATE,format='MP3',bitrate_mode='VARIABLE',compression_level=.46)
    preview = fp.getvalue()
    fp.seek(0)
    decoded, sr = sf.read(fp)
    assert sr == RATE and decoded.shape == pcm.shape and np.isfinite(decoded).all()
    snrs = []
    for i in (0,len(x)+GAP):
        a,b = pcm[i:i+len(x)],decoded[i:i+len(x)]
        snrs.append(float(10*np.log10((1e-20+np.sum(a*a))/(1e-20+np.sum((a-b)**2)))))
    return preview, scale, snrs


def trial(route, index, row, control, source, directory, digest):
    scene,x,onset,cue,mask = source
    assert row['room'] == scene and row['first_ms'] == control['first_ms']
    digest.update(x)
    y = np.zeros_like(x)
    codes = np.zeros(SAMPLES//96, dtype=np.int32)
    route(x.ctypes.data, y.ctypes.data, codes.ctypes.data, len(codes))
    assert np.isfinite(y).all() and float(abs(y).max()) == float(row['peak'])
    ends = (np.arange(len(codes))+1)*96
    expected = {'T3':2,'T4':3}.get(row['kind'],1)
    changes = np.r_[True,codes[1:]!=codes[:-1]]
    named = np.flatnonzero((codes==expected) & changes & (ends>onset))
    opened = np.flatnonzero((codes>0) & (ends>onset))
    named_ms = (int(ends[named[0]])-onset)/16 if len(named) else None
    opened_ms = (int(ends[opened[0]])-onset)/16 if len(opened) else None
    number = lambda key: float(row[key]) if row[key] else None
    assert named_ms == number('first_ms') and opened_ms == number('first_open_ms')
    valid = mask[:-64]
    a = x[:-64][valid].astype(float)
    b = y[64:][valid].astype(float)
    ratio = float(10*np.log10((1e-18+np.sum(b*b))/(1e-18+np.sum(a*a))))
    assert abs(ratio-number('active_delta_db')) < .000001
    # Downsample the clean event energy for the visual reference only.
    energy = np.sqrt((cue.reshape(-1,96,2)**2).mean(axis=(1,2)))
    bars = np.rint(np.pad(energy,(0,3)).reshape(-1,10).max(axis=1)*100/energy.max())
    spans = [[int(i),int(codes[i])] for i in np.flatnonzero(changes)]
    file = directory / f'{index:03}.mp3'
    preview, scale, snrs = pair(x,y)
    file.write_bytes(preview)
    item = dict(id=index, kind=row['kind'], snr=number('snr_db'), room=scene, onset=onset,
                opened=opened_ms, named=named_ms, ears=[number('left_db'),number('right_db')],
                delta=ratio, projection=number('matched_warning_db'), settled=number('settled_fraction'),
                first=number('first_100ms_settled_fraction'), unity=float(control['active_delta_db']),
                spans=spans, cue=bars.astype(int).tolist(), gain=scale, mp3=sha(file),
                original=hashlib.sha256(x).hexdigest(), output=hashlib.sha256(y).hexdigest())
    return item,snrs


def build():
    check_plan(FIELD)
    record, control = check_route(FIELD), check_route(FIELD,unity=True)
    assert record['input_sha256'] == control['input_sha256']
    source = FIELD / str(SEED) / 'alarm_route.csv'
    values = rows(source)
    paired = rows(FIELD / f'{SEED}-unity'/ 'alarm_route.csv')
    pool, credits = rooms()
    (ROOT/'core/out').mkdir(exist_ok=True,parents=True)
    lib = ROOT/'core/out/reproduce.dylib'
    subprocess.run(['clang','-O3','-shared','tests/alarm_route.c','qnx/src/extended_adapter.c',
                    *['core/'+key+'.c' for key in 'safety limiter fit ladder mixer pipeline'.split()],
                    '-o', lib],cwd=ROOT,check=True)
    route = ct.CDLL(str(lib)).route
    route.argtypes = [ct.c_void_p]*3 + [ct.c_int]
    route.restype = None
    rng = np.random.default_rng(SEED)
    digest = hashlib.sha256()
    cases, metrics = [], []
    TARGET.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'core/out') as temp:
        stage = Path(temp)
        for kind in TYPES:
            for snr in np.linspace(-10,10,100):
                i = len(cases)
                assert values[i]['kind'] == kind and float(values[i]['snr_db']) == snr
                item,quality = trial(route, i+1, values[i], paired[i],
                    stimulus(kind,snr,pool,rng), stage, digest)
                cases.append(item)
                metrics.append(quality)
                if len(cases)%50==0:print('Reproduced',len(cases),flush=True)
        assert digest.hexdigest() == record['input_sha256']
        evidence = dict(seed=SEED,input_sha256=digest.hexdigest(),csv_sha256=sha(source),
                        rate=RATE,samples=SAMPLES,gap=GAP,delay=64,blocks=SAMPLES//96,
                        cases=cases)
        (stage/'index.json').write_text(json.dumps(evidence,separators=(',',':'),allow_nan=False)+'\n')
        report = dict(events=len(cases),input_sha256=digest.hexdigest(),index_sha256=sha(stage/'index.json'),
                      room_and_output_preview_snr_min_median_db=np.percentile(metrics,[0,50],axis=0).tolist(),
                      bytes=sum(f.stat().st_size for f in stage.glob('*.mp3')),
                      mp3='Stereo, input and output concatenated with one common gain. 300 ms separator.',
                      checks='Every input byte, first opening, first correct name, peak and active event delta against the frozen field trial.')
        TARGET.mkdir(exist_ok=True)
        for f in sorted(stage.iterdir()):
            os.replace(f,TARGET/f.name)
        credit_text = json.dumps(credits,indent=2,ensure_ascii=False)
        assert '/Users/' not in credit_text
        (FIELD/'alarm_credits.json').write_text(credit_text+'\n')
        (FIELD/'alarm_playback.json').write_text(json.dumps(report,indent=2)+'\n')
        print(report)


if __name__ == '__main__':
    build()
