"""Run the frozen single-channel directional estimate on host, WebAssembly and QNX."""
import json
import subprocess

import numpy as np

from guest import ROOT, BIN, digest, helper, infer

OUT=ROOT/'direction/out'
FIELD=ROOT/'docs/evidence/field'
SOURCE=OUT/'challenge'
DEST=OUT/'results'
MODEL=ROOT/'direction/model.json'
TYPES=['head_on','slight_turn','diffuse','alone','off_axis','same_direction']


def read(path):
    return json.loads(path.read_text())


def dump(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')


def load():
    model=read(MODEL)
    for name,value in model['source_sha256'].items():
        if digest((ROOT/name).read_bytes())!=value:
            raise ValueError('The spatial model or challenge definition changed')
    data=read(SOURCE/'manifest.json')
    signals=np.load(SOURCE/'stereo.npy',mmap_mode='r')
    assert signals.shape==(180,96000,4) and data['seed']==771043
    assert data['sha256']==digest_file(SOURCE/'stereo.npy')
    splits=[data,model['train_inputs'],model['validation_inputs']]
    for key in ['voices','heads']:
        sets=list(map(lambda s:set(s[key]),splits))
        assert sum(map(len,sets))==len(set.union(*sets))
    assert set(data['heads'])=={'subject_012','subject_015','subject_017','subject_018'}
    assert not set(data['heads'])&{'subject_003','subject_021','subject_165'}
    assert len(data['rows'])==len(signals)
    for i,row in enumerate(data['rows']):
        assert row['kind']==TYPES[i%6] and row['seed']==771043+i
        assert row['head'] in data['heads'] and digest(signals[i].tobytes())==row['sha256']
        assert all(item[0].split('-')[0] in data['voices'] for group in row['utterances'] for item in group)
    return signals,data


def digest_file(path):
    import hashlib
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def snr(ref,y):
    x=ref.astype('d')-np.mean(ref,dtype='d')
    y=y.astype('d')-np.mean(y,dtype='d')
    norm=lambda a: np.sum(a*a)+1e-18
    p=x*np.sum(x*y)/norm(x)
    return 10*np.log10([norm(x)/norm(x-y),norm(p)/norm(p-y),norm(y)/norm(x)])


def compare(ref,measured):
    assert ref.shape==measured.shape and np.isfinite(measured).all()
    diff=ref.astype('d')-measured
    return dict(max_abs=float(abs(diff).max()),signal=float((ref.astype('d')**2).sum()),error=float((diff**2).sum()))


def record():
    x,data=load()
    DEST.mkdir(parents=True,exist_ok=True)
    wav=ROOT/'site/listen/front.wasm'
    programs={k:digest_file(path) for k,path in (('qnx',BIN),('browser',wav),('host',OUT/'front-host'))}
    args=['node',ROOT/'direction/wasm_test.cjs','1000']
    counts=[]
    rows=[]
    with helper() as program:
        for i,(raw,meta) in enumerate(zip(x,data['rows'])):
            stereo=np.array(raw[:,:2],dtype='<f4',order='C')
            source=stereo.tobytes()
            host=subprocess.run([OUT/'front-host','stream'],input=source,check=True,capture_output=True)
            ref=np.frombuffer(host.stdout,'<f4')
            wasm=np.frombuffer(subprocess.check_output(args,input=source,timeout=12),'<f4')
            saved=DEST/(str(meta['seed'])+'.npz')
            if saved.exists():
                with np.load(saved,allow_pickle=False) as f:
                    assert f['program']==programs['qnx'] and f['source']==meta['sha256']
                    qnx,durations=f['qnx'],f['durations']
            else:
                qnx,durations=infer(program,stereo,True)
                np.savez(saved,qnx=qnx,durations=durations,program=programs['qnx'],source=meta['sha256'])
            assert len(durations)==1000 and np.isfinite(qnx).all() and not qnx[:64].any()
            counts.extend(durations)
            before=snr(raw[:-64,2],stereo[:-64].mean(axis=1))
            after=snr(raw[:-64,2],qnx[64:])
            rows.append(dict(index=i,seed=meta['seed'],kind=meta['kind'],head=meta['head'],
                angles=meta['angles'], utterances=meta['utterances'],data_sha256=meta['sha256'],
                before=before.tolist(),after=after.tolist(),qnx_sha256=digest(qnx.tobytes()),
                elapsed_sha256=digest(durations.tobytes()),host=compare(qnx,ref),browser=compare(qnx,wasm)))
            if i%10==9 or i==0:
                print(i+1,'of',len(x),'QNX recordings verified',flush=True)
    t=np.array(counts)/1e6
    groups={}
    for k in TYPES:
        subset=[r for r in rows if r['kind']==k]
        assert len(subset)==30
        before=np.array([r['before'] for r in subset])
        after=np.array([r['after'] for r in subset])
        delta=after-before
        groups[k]=dict(n=len(subset),before=before.mean(axis=0).tolist(),after=after.mean(axis=0).tolist(),
            mean=delta.mean(axis=0).tolist(),median=np.median(delta,axis=0).tolist(),
            better=(delta>0).sum(axis=0).tolist(),worse=(delta<0).sum(axis=0).tolist())
        print(k,'SNR change',round(groups[k]['mean'][0],3),'dB / better',groups[k]['better'][0],flush=True)
    parity={}
    for platform in ['host','browser']:
        peak=max(r[platform]['max_abs'] for r in rows)
        score=10*np.log10(sum(r[platform]['signal'] for r in rows)/(1e-24+sum(r[platform]['error'] for r in rows)))
        parity[platform]=dict(max_abs=peak,snr_db=score)
        print(platform,parity[platform])
    details=FIELD/'direction_trials.jsonl'
    details.write_text(''.join(json.dumps(r,separators=(',',':'),allow_nan=False)+'\n' for r in rows))
    publish_times(rows)
    report=dict(seed=data['seed'],manifest=digest_file(SOURCE/'manifest.json'),trials_sha256=digest_file(details),
        data_sha256=data['sha256'],model_sha256=digest_file(MODEL),programs=programs,
        voices=data['voices'],heads=data['heads'],parity=parity,
        metrics=['SNR dB','SI-SNR dB','level relative to target dB'],delay=64,
        fit=False,hearing_score=False,source='QNX 8.0 AArch64 helper before mix or fitting, compared to target at the center of the two ears.',
        groups=groups,timing=dict(periods=len(t),p50_ms=float(np.median(t)),p99_ms=float(np.percentile(t,99)),
            max_ms=float(t.max()),over_6ms=int((t>6).sum()),scope='Elapsed inside the guest front_block call, including scheduling. Offline transport excluded.'))
    dump(FIELD/'direction.json',report)
    print(report['timing'])
    assert all(r['max_abs']<1e-4 and r['snr_db']>=80 for r in parity.values())


def publish_times(rows):
    times=[]
    for row in rows:
        with np.load(DEST/(str(row['seed'])+'.npz'),allow_pickle=False) as f:
            y,t=f['qnx'],f['durations']
        assert digest(t.tobytes())==row['elapsed_sha256'] and t.shape==(1000,) and t.dtype=='<u8'
        assert digest(y.tobytes())==row['qnx_sha256'] and y.shape==(96000,) and y.dtype=='<f4'
        assert np.isfinite(y).all() and abs(y).max()<=1 and not np.any(y[:64])
        times.append(dict(seed=row['seed'],nanoseconds=t.tolist()))
    (FIELD/'direction_times.jsonl').write_text(''.join(
        json.dumps(r,separators=(',',':'))+'\n' for r in times))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Measurements require assertions enabled')
    record()
