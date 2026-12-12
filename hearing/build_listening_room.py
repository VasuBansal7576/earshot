"""Build six matched listening tracks for each of the 30 scored scenes.

Run with hearing/.venv/bin/python from the repository. The original fault
excerpt stays in its archive. All current A/B pairs use the current capture.
"""
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf
import empathy_qnx as emp

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'qnx'))
import hearing_trial as h

E=h.E
AUDIO=ROOT/'site/audio/room'
LISTEN=ROOT/'site/listen'


def measure(data):
    result=subprocess.run(['ffmpeg','-hide_banner','-nostats','-f','f32le','-ar','16000','-ac','2',
        '-i','-','-af','ebur128=peak=true','-f','null','-'],input=np.array(data,dtype='<f4').tobytes(),
        capture_output=True,check=True)
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS',result.stderr.decode())[-1])


def group(folder,key,tracks,records):
    # One constant per clip. No extra dynamics, gating or time stretching.
    levels=[measure(x) for x in tracks]
    gains=[10**(-level/20) for level in levels]
    target=min(10**(-23/20),.78/max(np.max(abs(x))*g for x,g in zip(tracks,gains)))
    decoded=[]
    for j,(x,g) in enumerate(zip(tracks,gains)):
        path=folder/f'{key}-{j}.mp3'
        gain=g*target
        assert np.max(abs(x*gain))<.8
        subprocess.run(['ffmpeg','-loglevel','error','-y','-f','f32le','-ar','16000','-ac','2','-i','-',
                        '-codec:a','libmp3lame','-b:a','96k',str(path)],input=np.array(x*gain,dtype='<f4').tobytes(),
                       check=True)
        out,sr=sf.read(path)
        assert sr==16000 and out.shape==x.shape and np.isfinite(out).all()
        level=measure(out)
        decoded.append(level)
        records[path.stem]=dict(gain=gain,source_lufs=levels[j],lufs=level,
            pcm_sha256=h.sha(x.astype('<f4').tobytes()),mp3_sha256=h.sha(path.read_bytes()),
            samples=len(x),peak=float(np.max(abs(out))))
    assert max(decoded)-min(decoded)<.6,(key,decoded)
    return decoded


def tracks(scene):
    name=scene['scene']
    scene_id=f"scene_{scene['id']:04d}_{name}"
    demos=[]
    for ai in (True,False):
        meta=h.validate(scene_id,'moderate',ai)
        folder,source=h.paths(scene_id,'moderate',ai)
        mix,rate=sf.read(folder/'in.wav')
        assert rate==16000 and mix.shape==(96000,2)
        out,sy=sf.read(folder/'out.wav')
        assert sy==rate and out.shape==mix.shape
        if ai:
            demos.append(mix[:-meta['latency_samples']])
        else:
            assert np.array_equal(demos[0],mix[:-meta['latency_samples']])
        demos.append(out[meta['latency_samples']:])
    assert all(a.shape==(96000-h.LATENCY,2) for a in demos)
    gain=emp.common.db_spl_to_rms(emp.common.REF_LEVEL_DB_SPL)/emp.common.rms(mix)
    result=[]
    for x in demos:
        np.random.seed(emp.sq.cec2_seed(scene_id))
        result.append(emp.msbg_fixed_gain(x,16000,gain))
    return demos,result


def main():
    scores=h.read(E/'hearing.json')
    assert scores['scores_sha256']==h.sha((E/'scores.csv').read_bytes())
    scenes={}
    with (E/'scores.csv').open() as f:
        for row in csv.DictReader(f):
            if row['set']!='eval':
                continue
            sid=row['scene_id']
            i=int(sid.split('_')[1])
            item=scenes.setdefault(i,dict(id=i,scene=sid[11:],score={},levels={}))
            item['score'][row['condition']]=float(row['haspi'])
    assert list(scenes)==list(range(30))
    AUDIO.mkdir(parents=True,exist_ok=True)
    manifest={}
    with TemporaryDirectory(dir=ROOT/'hearing/out') as temp:
        folder=Path(temp)
        for i,scene in scenes.items():
            direct,virtual=tracks(scene)
            scene['levels']['direct']=group(folder,i,direct,manifest)
            scene['levels']['simulation']=group(folder,str(i)+'s',virtual,manifest)
            print('Matched',i,scene['levels'],flush=True)
        assert len(manifest)==180 and all(r['peak']<1 for r in manifest.values())
        for p in sorted(folder.iterdir()):
            os.replace(p,AUDIO/p.name)
    waves={}
    for p in sorted(AUDIO.glob('*.mp3')):
        x,_=sf.read(p)
        peaks=np.array([np.max(abs(b)) for b in np.array_split(x,120)])
        waves[p.stem]=np.round(95*np.sqrt(peaks/max(peaks))).astype(int).tolist()
    with (ROOT/'docs/evidence/handoff.csv').open() as f:
        old=[float(r['output_peak']) for r in csv.DictReader(f)]
    assert len(old)==1000
    waves['detail']=np.round(95*np.sqrt(np.array(old[480:505])/.502)).astype(int).tolist()
    h.save(E/'listening.json',dict(scenes=30,source_scores_sha256=scores['scores_sha256'],
           conditions=['unaided','earshot','fitted_raw'],suffix_s='Offline moderate MSBG simulation',
           matching='One constant gain per MP3. Levels measured on decoded audio.',files=manifest))
    (LISTEN/'data.js').write_text('const scenes = '+json.dumps(list(scenes.values()),indent=1)+';\nconst earshotStudy = '+json.dumps(scores['eval'],separators=(',',':'))+';\n')
    (LISTEN/'waves.js').write_text('const peaks = '+json.dumps(waves,separators=(',',':'))+';\n')


if __name__=='__main__':
    main()
