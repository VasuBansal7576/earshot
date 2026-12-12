"""Audit delivery media using the actual decoded movie. Never play through a speaker."""
import argparse
import hashlib
import json
import os

os.environ['HF_HUB_OFFLINE']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['VECLIB_MAXIMUM_THREADS']='1'

import numpy as np
import soundfile as sf
import subprocess
import re
from pathlib import Path

from facts import Evidence,read,sha
from script import CLIPS, FPS, H, MASTER, OUT, SOURCE, SR, STORY, W
from sound import measure,write


def hear(timeline,film):
    from faster_whisper import WhisperModel
    from huggingface_hub import snapshot_download
    model_dir=snapshot_download('Systran/faster-whisper-small.en',
        revision='d1d751a5f8271d482d14ca55d9e2deeebbae577f',
        allow_patterns=['config.json','model.bin','tokenizer.json','vocabulary.txt'],local_files_only=True)
    model=WhisperModel(model_dir,device='cpu',compute_type='int8',local_files_only=True,cpu_threads=2)
    parts,meta=model.transcribe(str(film),language='en',word_timestamps=True,condition_on_previous_text=False,
                     temperature=0,beam_size=5)
    heard=[(w.word,w.start,w.end) for segment in parts for w in segment.words]
    result={}
    for beat in timeline['beats']:
        key=beat['id']
        a=beat['start']/FPS
        b=a+beat['frames']/FPS
        text=''.join(w for w,s,e in heard if a<=(s+e)/2<b).strip()
        result[key]=dict(reference=' '.join(c for l,r,c in beat['caps']),asr=text)
        print(key,'·',text,flush=True)
    write(OUT/'asr.json',result)
    write(OUT/'asr-words.json',heard)


def watch(path,timeline):
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',path]))
    v,a=info['streams']
    assert v['codec_name']=='h264' and v['pix_fmt']=='yuv420p'
    assert v['width']==W and v['height']==H and int(v['nb_frames'])==timeline['frames']
    assert v['avg_frame_rate']==str(FPS)+'/1'
    assert a['codec_name']=='aac' and a['channels']==2 and a['sample_rate']==str(SR)
    seconds=float(info['format']['duration'])
    assert abs(float(v['duration'])-float(a['duration']))<1/FPS and seconds<180
    # Decode every frame and flag missing pictures. Use the actual delivery
    # file so a truncated encode cannot be hidden by the master clock.
    cmd=['ffmpeg','-nostdin','-v','error','-xerror','-threads','3','-i',str(path),
         '-an','-vf','scale=64:36:flags=area,format=gray','-f','rawvideo','-']
    frames=np.frombuffer(subprocess.check_output(cmd),dtype=np.uint8).reshape(-1,64*36)
    assert len(frames)==timeline['frames']
    dynamic=np.ptp(frames,axis=1)
    assert dynamic.min()>75
    for beat in timeline['beats']:
        if beat['id'] not in CLIPS:
            continue
        start=beat['start']
        f=frames[start:start+beat['frames']]
        assert len({row.tobytes() for row in f})>=len(f)*.42,beat['id']
    return dict(codec=v['codec_name'],pixel=v['pix_fmt'],size=[W,H],fps=FPS,frames=len(frames),
                audio=a['codec_name'],channels=2,rate=SR,seconds=seconds,minimum_frame_range=int(dynamic.min()),
                sha256=sha(path),bytes=path.stat().st_size)


def listen(path,timeline):
    voice,rate=sf.read(MASTER/'sound.wav',dtype='float32')
    decoded=np.frombuffer(subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),'-vn',
              '-ar',str(SR),'-ac','2','-f','f32le','-']),dtype='<f4').reshape(-1,2)
    assert rate==SR and 0<=len(decoded)-len(voice)<=2048
    decoded=decoded[:len(voice)]
    lu,peak=measure(decoded)
    assert -27<lu<-13 and peak<-.8 and np.isfinite(decoded).all()
    results={}
    for beat in timeline['beats']:
        if beat['id']=='credits':
            continue
        i=beat['start']*(SR//FPS)
        n=beat['frames']*(SR//FPS)
        x=voice[i:i+n].astype(np.float64)
        y=decoded[i:i+n].astype(np.float64)
        corr=(x*y).sum(axis=0)/np.sqrt((x*x).sum(axis=0)*(y*y).sum(axis=0))
        snr=10*np.log10((x*x).sum() / ((x-y)**2).sum())
        level,p=measure(y)
        assert min(corr)>.99 and snr>18 and p<-.8,(beat['id'],corr,snr,p)
        results[beat['id']]=dict(min_correlation=float(min(corr)),snr_db=float(snr),lufs=level,peak_dbtp=p)
    for k1,k2 in [('before','after'),('one','two')]:
        assert abs(results[k1]['lufs']-results[k2]['lufs'])<=.5
    return dict(integrated_lufs=lu,peak_dbtp=peak,shots=results)


def verify_captions(timeline):
    srt=(MASTER/'Earshot.srt').read_text().strip()
    vtt=(MASTER/'Earshot.vtt').read_text().strip()
    assert vtt.startswith('WEBVTT\n\n')
    def seconds(s):
        h,m,tail=s.split(':')
        return 3600*int(h)+60*int(m)+float(tail.replace(',','.'))
    cues=srt.split('\n\n')
    assert len(cues)==timeline['captions']
    last=0
    for i,(s,v) in enumerate(zip(cues,vtt[8:].split('\n\n'),strict=True),1):
        n,stamp,*words=s.splitlines()
        assert int(n)==i and len(words)<=2 and max(map(len,words))<=50
        assert v==s.replace(stamp,stamp.replace(',','.'))
        a,b=map(seconds,stamp.split(' --> '))
        assert last<=a<b<=timeline['duration_s']
        last=b
    return dict(count=len(cues),srt_sha256=sha(MASTER/'Earshot.srt'),vtt_sha256=sha(MASTER/'Earshot.vtt'))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--asr',action='store_true')
    ap.add_argument('--audio-only',action='store_true')
    args=ap.parse_args()
    if args.audio_only:
        hear(read(MASTER/'timeline.json'),MASTER/'sound.wav')
    else:
        d=Evidence()
        path=MASTER/'Earshot.mp4'
        inputs=read(MASTER/'inputs.json')
        assert d.inputs()==inputs, 'Render inputs have changed since encoding.'
        proof=dict(movie=watch(path,d.timeline),audio=listen(path,d.timeline),captions=verify_captions(d.timeline),inputs=inputs)
        write(MASTER/'verification.json',proof)
        print('Verified',proof['movie'],proof['audio']['integrated_lufs'],'LUFS',proof['audio']['peak_dbtp'],'dBTP',flush=True)
        if args.asr:
            hear(d.timeline,path)
