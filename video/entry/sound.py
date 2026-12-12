"""Generate narration locally and assemble a 48 kHz stereo master, never playing it."""
import argparse
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import textwrap

for key in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS'):
    os.environ[key]='1'

import numpy as np
import soundfile as sf

from script import AUDIO_CAPTIONS, CLIPS, FPS, MASTER, SOURCE, SR, STORY, VERBATIM, voice_line


TTS='hexgrad/Kokoro-82M'
REV='f3ff3571791e39611d31c381e3a41a3af07b4987'
VOICE='af_heart'
ASSETS={
    'config.json':'5abb01e2403b072bf03d04fde160443e209d7a0dad49a423be15196b9b43c17f',
    'kokoro-v1_0.pth':'496dba118d1a58f5f3db2efc88dbdc216e0483fc89fe6e47ee1f2c53f18ad1e4',
    'voices/af_heart.pt':'0ab5709b8ffab19bfd849cd11d98f75b60af7733253ad0d67b12382a102cb4ff',
}
TAIL={'answer':.44,'after':.34,'before':.29,'siren':.35,'crash':.44,'ami':.40,'setup':.54,'close':.56}
LEAD={'question':.42,'answer':.25,'meet':.24}
WAIT={'answer':.45,'stress':.32,'zoom':.31,'question':.33}
TRUE_PEAK=-2.5
LENGTH=SR//FPS


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


@lru_cache(maxsize=1)
def pipeline():
    import torch
    from huggingface_hub import hf_hub_download
    from kokoro import KModel, KPipeline

    torch.set_num_threads(2)
    torch.manual_seed(7)
    paths=[]
    for name, expected in ASSETS.items():
        p=hf_hub_download(TTS,name,revision=REV, local_files_only=True)
        assert sha(Path(p).read_bytes())==expected
        paths.append(p)
    cfg,weights,voice=paths
    model=KModel(repo_id=TTS,config=cfg,model=weights).eval()
    return KPipeline(lang_code='a',repo_id=TTS,model=model),voice


def audio(data,rate,channels):
    x=np.ascontiguousarray(data,dtype='<f4')
    args=['ffmpeg','-hide_banner','-v','error','-threads','1','-f','f32le','-ar',str(rate),'-ac',str(channels),'-i','-',
          '-af','aresample=48000:filter_size=64:cutoff=0.94','-ar',str(SR),'-ac','2','-f','f32le','-']
    output=subprocess.run(args,input=x.tobytes(),stdout=subprocess.PIPE,check=True)
    return np.frombuffer(output.stdout,'<f4').reshape(-1,2).copy()


def measure(x):
    result=subprocess.run(['ffmpeg','-nostats','-hide_banner','-threads','1','-f','f32le','-ar',str(SR),'-ac','2','-i','-',
           '-af','ebur128=peak=true','-f','null','-'],input=x.astype('<f4').tobytes(),capture_output=True,check=True)
    info=result.stderr.decode().split('Summary:')[-1]
    return (float(re.search(r'I:\s*(-?[\d.]+) LUFS',info)[1]),
            float(re.search(r'Peak:\s*(-?[\d.]+) dBFS',info)[1]))


def say(plain,speed):
    text=voice_line(plain)
    material=json.dumps([TTS,REV,VOICE,speed,text]).encode()
    path=SOURCE/'speech'/(sha(material)[:24]+'.wav')
    if not path.exists():
        import torch
        pipe,voice=pipeline()
        torch.manual_seed(int(sha(material)[:8],16))
        parts=[]
        phones=[]
        for part in pipe(text,voice=voice,speed=speed):
            _,phon,chunk=part
            parts.append(chunk.detach().cpu().numpy().flatten())
            phones.append(phon)
        x=np.concatenate(parts)
        use=np.flatnonzero(abs(x)>.003)
        assert len(use)
        x=x[max(use[0]-960,0):use[-1]+1201]
        assert np.isfinite(x).all()
        sf.write(path,x,24000,subtype='FLOAT')
        path.with_suffix('.txt').write_text(text+'\n'+' '.join(phones)+'\n')
    x,rate=sf.read(path,dtype='float32')
    assert rate==24000
    return audio(x,rate,1),path.name


def original(name,first,last,manifest):
    raw=(SOURCE/(name+'.f32')).read_bytes()
    assert sha(raw)==manifest[name]['pcm_sha256']
    data=np.frombuffer(raw,'<f4').reshape(-1,2)[first:last]
    assert len(data)==last-first and np.isfinite(data).all()
    x=audio(data,16000,2)
    assert len(x)==3*(last-first)
    # Protect only the edits at the edges. No dynamic processing within the phrase.
    w=np.sin(np.linspace(0,np.pi/2,576))[:,None]**2
    x[:len(w)]*=w
    x[-len(w):]*=w[::-1]
    return x


def prepare(speed):
    (SOURCE/'speech').mkdir(exist_ok=True,parents=True)
    manifest=json.loads((SOURCE/'audio.json').read_text())
    groups={'before':'question','after':'question','one':'turn','two':'turn'}
    sound={}
    detail={}
    levels={}
    for beat, lines in STORY:
        if beat=='credits':
            continue
        if not lines:
            sound[beat]=[(original(*CLIPS[beat],manifest),CLIPS[beat][0])]
        else:
            sound[beat]=[say(line,speed) for line in lines]
        for i,(x,name) in enumerate(sound[beat]):
            key=f'{beat}.{i}'
            lu,peak=measure(x)
            group=groups.get(beat,beat if not lines else 'narration')
            target= -24.5 if beat=='siren' else (-19.0 if lines else -20.5)
            levels[group]=min(levels.get(group,target),target,lu+TRUE_PEAK-peak)
            detail[key]=dict(lufs=lu,peak=peak,id=name,seconds=len(x)/SR,group=group)
    # Uneven speech dynamics can leave all the spoken lines too quiet. Use one
    # true-peak check per line and the same desired loudness for each.
    for key,b in detail.items():
        target=levels[b['group']]
        if b['group']=='narration':
            target=min(-19.0,b['lufs']+TRUE_PEAK-b['peak'])
        b['gain_db']=target-b['lufs']
        b['rendered_lufs']=target
    return sound,detail


def timecode(sec,kind):
    ms=round(1000*sec)
    hh,rest=divmod(ms,3600000)
    mm,rest=divmod(rest,60000)
    s,ms=divmod(rest,1000)
    dot=',' if kind=='srt' else '.'
    return f'{hh:02d}:{mm:02d}:{s:02d}{dot}{ms:03d}'


def captions(beats):
    items=[]
    for beat in beats:
        start=beat['start']/FPS
        for a,b,t in VERBATIM.get(beat['id'],beat['caps']):
            items.append((start+a,start+b,t))
    previous=0
    for a,b,t in items:
        assert previous<=a+1e-6 and b>a and b-a>=.53,(a,b,t,previous)
        previous=b
    for kind in ('srt','vtt'):
        lines=['WEBVTT',''] if kind=='vtt' else []
        for i,(a,b,text) in enumerate(items):
            cap=textwrap.fill(text,width=47,break_long_words=False,break_on_hyphens=False)
            if len(cap.splitlines())>2:
                raise ValueError(cap)
            lines.extend([str(i+1),timecode(a,kind)+' --> '+timecode(b,kind),cap,''])
        (MASTER/('Earshot.'+kind)).write_text('\n'.join(lines)+'\n')
    return len(items)


def pause(seconds):
    return np.zeros((round(seconds*SR),2),np.float32)


def mix(speed,preview):
    MASTER.mkdir(parents=True,exist_ok=True)
    sound,detail=prepare(speed)
    music=[]
    beats=[]
    frame=0
    for beat,lines in STORY:
        caps=[]
        if beat=='credits':
            x=pause(5.3)
        else:
            bits=[pause(LEAD.get(beat,.135) if lines else 0)]
            for i,(clip,_) in enumerate(sound[beat]):
                p=sum(len(z) for z in bits)
                gain=detail[f'{beat}.{i}']['gain_db']
                bits.append(clip*10**(gain/20))
                if lines:
                    caps.append([p/SR, (p+len(clip))/SR, lines[i]])
                else:
                    caps=AUDIO_CAPTIONS[beat]
                if i+1<len(sound[beat]):
                    bits.append(pause(WAIT.get(beat,.23)))
            bits.append(pause(TAIL.get(beat,.24)))
            x=np.concatenate(bits)
        size=math.ceil(len(x)/LENGTH)
        music.append(np.pad(x,((0,size*LENGTH-len(x)),(0,0))))
        beats.append(dict(id=beat,start=frame,frames=size,caps=caps))
        print(f'{frame/FPS:7.2f}s  {beat:10} {size/FPS:6.2f}s',flush=True)
        frame+=size
    mix=np.concatenate(music).astype('<f4')
    assert len(mix)==frame*LENGTH and np.isfinite(mix).all()
    lu,peak=measure(mix)
    print(f'Film {frame} frames, {frame/FPS:.2f} seconds  {lu:.1f} LUFS  {peak:.1f} dBTP')
    assert peak <= -2.25
    if not preview:
        assert 145<=frame/FPS<=177.5
    sf.write(MASTER/'sound.wav',mix,SR,subtype='FLOAT')
    count=captions(beats)
    record=dict(duration_s=frame/FPS,frames=frame,rate=SR,channels=2,fps=FPS,lufs=lu,dbtp=peak,items=detail,
        voice=dict(model=TTS,revision=REV,style=VOICE,speed=speed),captions=count,beats=beats,
        sound_sha256=sha(mix.tobytes()),sources=json.loads((SOURCE/'audio.json').read_text()))
    write(MASTER/'timeline.json',record)
    return record


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--speed',type=float,default=1.04)
    ap.add_argument('--preview',action='store_true')
    args=ap.parse_args()
    mix(args.speed,args.preview)
