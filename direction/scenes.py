"""Private, seeded binaural mixtures with entirely separate development and test voices."""
from collections import defaultdict
from functools import lru_cache
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import urllib.request

import netCDF4
import numpy as np
from scipy import signal
import soundfile as sf

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'direction/out'
BANK=ROOT/'models/downloads/quality/BinauralCuratedDataset_mini/hrtf/CIPIC'
TEST=ROOT/'world/assets/librispeech/LibriSpeech/test-clean'
DEVELOP=ROOT/'models/downloads/dev-clean.tar.gz'
WANT='76f87d090650617fca0cac8f88b9416e0ebf80350acb97b343a85fa903728ab3'
WORLD={3,21,165}
VALID={8,9,10,11}
AUDIT={12,15,17,18}
SR=16000
SPLITS={'train':(2601,1600,19200),'validation':(8221,80,32064),'challenge':(771043,180,96000)}
KINDS=['head_on','slight_turn','diffuse','alone','off_axis','same_direction']


def digest(path):
    with path.open('rb') as raw:
        return hashlib.file_digest(raw,'sha256').hexdigest()


def prepare():
    if not DEVELOP.exists():
        temp=DEVELOP.with_suffix('.part')
        DEVELOP.parent.mkdir(parents=True,exist_ok=True)
        with urllib.request.urlopen('https://www.openslr.org/resources/12/dev-clean.tar.gz',timeout=120) as r:
            with temp.open('wb') as out:
                shutil.copyfileobj(r,out)
        if digest(temp)!=WANT:
            raise ValueError('Unexpected LibriSpeech development archive')
        temp.replace(DEVELOP)
    assert digest(DEVELOP)==WANT
    dest=OUT/'dev-clean'
    done=dest/'source.json'
    if not done.is_file():
        dest.mkdir(parents=True,exist_ok=True)
        saved={}
        with tarfile.open(DEVELOP,'r:gz') as tar:
            for entry in tar:
                name=Path(entry.name)
                if (not entry.isfile() or name.parts[:2]!=('LibriSpeech','dev-clean') or
                    name.suffix!='.flac' or not all(k.isdigit() for k in name.stem.split('-'))):
                    continue
                path=dest/name.name
                if name.name in saved:
                    raise ValueError('Duplicate utterance')
                raw=tar.extractfile(entry).read()
                path.write_bytes(raw)
                saved[path.name]=hashlib.sha256(raw).hexdigest()
        assert len(saved)==2703,len(saved)
        done.write_text(json.dumps(saved,indent=2)+'\n')
    index=json.loads(done.read_text())
    assert len(index)==2703 and all(digest(dest/k)==v for k,v in index.items())
    return [dest/k for k in sorted(index)]


def corpus(split):
    paths=sorted(TEST.glob('*/*/*.flac')) if split=='challenge' else prepare()
    files=defaultdict(list)
    for path in paths:
        files[path.name.split('-')[0]].append(path)
    speakers=sorted(files)
    assert len(speakers)==40
    if split!='challenge':
        speakers=speakers[-5:] if split=='validation' else speakers[:-5]
    return {k:files[k] for k in speakers}


def heads(split):
    paths={int(p.stem.split('_')[-1]):p for p in sorted(BANK.glob('subject_*.sofa'))}
    assert len(paths)==45 and WORLD|VALID|AUDIT<=paths.keys()
    selection=VALID if split=='validation' else AUDIT if split=='challenge' else paths.keys()-WORLD-VALID-AUDIT
    return [paths[k] for k in sorted(selection)]


@lru_cache(maxsize=48)
def responses(path):
    with netCDF4.Dataset(path) as f:
        fs=float(f.variables['Data.SamplingRate'][0])
        positions=np.asarray(f.variables['SourcePosition'][:])
        impulse=np.asarray(f.variables['Data.IR'][:])
    assert impulse.shape==(1250,2,200) and fs==44100
    az,el=np.deg2rad(positions[:,:2]).T
    coords=np.stack([np.cos(az)*np.cos(el),np.sin(az)*np.cos(el),np.sin(el)],axis=1)
    # Use only measurements within 27 degrees of the horizontal plane.
    use=abs(positions[:,1])<=27
    return coords[use],signal.resample_poly(impulse[use],160,441,axis=-1)


def response(path, angle, elevation):
    coords,ir=responses(path)
    a,e=np.deg2rad([angle,elevation])
    score=coords@np.array([np.cos(a)*np.cos(e),np.sin(a)*np.cos(e),np.sin(e)])
    return ir[np.argmax(score)]


def rms(a):
    return np.sqrt(np.mean(a*a)+1e-16)


def stretch(files,n,rng):
    # No pitch shift, time scaling or known clean phrases in the filter.
    chunks=[]
    names=[]
    size=0
    while size<n:
        path=files[rng.integers(len(files))]
        x,rate=sf.read(path)
        assert x.ndim==1 and rate==SR and np.isfinite(x).all()
        if len(x)>n:
            cut=int(rng.integers(len(x)-n+1))
            x=x[cut:cut+n]
        else:
            cut=0
        if rms(x)<1e-4:
            continue
        names.append([path.stem,cut])
        chunks.append(x)
        size+=len(x)
    return np.concatenate(chunks)[:n],names


def project(x,head,angle,rng,wet):
    elevation=rng.uniform(-10,10)
    ir=response(head,angle,elevation)
    direct=signal.oaconvolve(x[None,:],ir,axes=1)[:,:len(x)]
    taps=np.zeros((2,1984))
    for _ in range(9):
        delay=int(rng.uniform(.002,.067)*SR)
        h=response(head,rng.uniform(-175,175),rng.uniform(-25,24))
        taps[:,delay:delay+h.shape[-1]]+=h*np.exp(-delay/460)*rng.normal()
    tail=signal.oaconvolve(x[None,:],taps,axes=1)[:,:len(x)]
    return (direct/rms(direct)+tail*wet/rms(tail)).T


def mixture(seed,n,pool,subjects,kind):
    rng=np.random.default_rng(seed)
    head=subjects[rng.integers(len(subjects))]
    wet=10**(rng.uniform(-22,-8)/20)
    count=int(rng.integers(1,4))
    if kind=='head_on':
        angle=0
    elif kind=='slight_turn':
        angle=rng.choice([-1,1])*rng.uniform(5,13)
    elif kind=='diffuse':
        angle=rng.uniform(-5,5)
        count=4
        wet=10**(-8/20)
    elif kind=='alone':
        angle=rng.uniform(-10,10)
        count=0
    elif kind=='off_axis':
        angle=rng.choice([-1,1])*rng.uniform(42,64)
    elif kind=='same_direction':
        angle=0
        count=1
    else:
        angle=0 if rng.random()<.40 else rng.uniform(-13,13)
        if rng.random()<.09:
            count=0
    angles=[float(angle)]
    sign=rng.choice([-1,1])
    for k in range(count):
        a=sign*(-1)**k*rng.uniform(30,105)
        if kind=='off_axis' and k==0:
            a=0
        if kind=='same_direction':
            a=0
        angles.append(float(a))
    talkers=rng.choice(sorted(pool),len(angles),replace=False)
    meta=dict(seed=seed,kind=kind,head=head.stem,angles=angles,wet=float(wet),utterances=[])
    noise=np.zeros((n,2))
    for i,(a,talker) in enumerate(zip(angles,talkers)):
        dry,chosen=stretch(pool[talker],n,rng)
        meta['utterances'].append(chosen)
        source=project(dry,head,a,rng,wet)
        if i==0:
            target=source
        else:
            noise+=source*10**(rng.uniform(-4,4)/20)
    snr=rng.uniform(-7,6)
    if count:
        noise*=10**(-snr/20)*rms(target)/rms(noise)
    env=signal.lfilter([.12],[1,-.88],rng.normal(size=noise.shape),axis=0)
    env*=10**(rng.uniform(-36,-16)/20)*rms(target)/rms(env)
    if kind!='alone':
        noise+=env
    bias=10**(rng.uniform(-.7,.7)/20)
    x=(target+noise)*np.array([bias,1/bias])
    gain=min(.80/max(abs(x.min()),abs(x.max())),10**(rng.uniform(-32,-21)/20)/rms(x))
    meta.update(source_snr_db=float(snr) if count else None,trim=float(gain))
    # The reference is the clean, reverberant stereo target, mixed to center.
    data=np.column_stack((x,target.mean(axis=1),dry*rms(target)/rms(dry))).astype('<f4')*np.float32(gain)
    return data,meta


def generate(split):
    seed,count,n=SPLITS[split]
    pool=corpus(split)
    subjects=heads(split)
    print(split,len(pool),'voices,',len(subjects),'heads,',count,'examples',flush=True)
    dest=OUT/split
    dest.mkdir(parents=True,exist_ok=True)
    rows=[]
    mem=np.lib.format.open_memmap(dest/'stereo.npy',mode='w+',dtype='<f4',shape=(count,n,4))
    for i in range(count):
        kind='train' if split=='train' else KINDS[i%len(KINDS)] if split=='challenge' else KINDS[i%4]
        data,meta=mixture(seed+i,n,pool,subjects,kind)
        assert data.shape==(n,4) and np.isfinite(data).all()
        mem[i]=data
        meta['sha256']=hashlib.sha256(data.tobytes()).hexdigest()
        rows.append(meta)
        if i%100==99:
            print(i+1,'ready',flush=True)
    mem.flush()
    path=dest/'manifest.json'
    doc=dict(split=split,seed=seed,rate=SR,voices=sorted(pool),heads={p.stem:digest(p) for p in subjects},
             rows=rows,sha256=digest(dest/'stereo.npy'))
    path.write_text(json.dumps(doc,indent=1,allow_nan=False)+'\n')
    print(split,doc['sha256'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('split',nargs='+',choices=tuple(SPLITS))
    args=p.parse_args()
    for split in args.split:
        generate(split)
