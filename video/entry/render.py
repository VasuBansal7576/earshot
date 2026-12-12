"""Render actual evidence with editorial overlays. No system audio device is involved."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image,ImageDraw

from facts import Evidence, sha
from paper import BLUE, INK, MINT, MUTED, PAPER, PAPER as BG, Paper, font, ease
from scenes import Stories
from script import FPS, H, MASTER, OUT, W

SHOTS=OUT/'frames'


def clashes(p):
    for i,(s,a,z) in enumerate(p.boxes):
        if z<22:
            yield f'small {z} {s}'
        for t,b,w in p.boxes[:i]:
            x=min(a[2],b[2])-max(a[0],b[0])
            y=min(a[3],b[3])-max(a[1],b[1])
            if x>6 and y>8:
                yield f'{s} overlaps {t} by {x} x {y}'


def inspect(story):
    SHOTS.mkdir(exist_ok=True,parents=True)
    issues=Counter()
    stills=[]
    labels=[]
    for j,(key,beat) in enumerate(story.data.beats.items()):
        n=beat['frames']
        variants=[0,1,n//4,n//2,3*n//4,n-1]
        for a,b,s in beat['caps']:
            variants.extend([int(a*FPS), int((a+b)*FPS/2),int(b*FPS)-1])
        if key=='crash':
            variants.extend(range(0,n,3))
        for k in sorted(set(variants)):
            p=story.page(key,k)
            for v in clashes(p):
                issues[(key,v)]+=1
            if k==n//2:
                p.img.save(SHOTS/(key+'.png'),compress_level=2)
                stills.append(p.img.resize((560,315),Image.Resampling.LANCZOS))
                labels.append(f"{j+1:02}   {beat['start']/FPS:05.1f}s    {key}")
            if key in ('mix','fit','guest','close','zoom','alarms','score','siren','crash') and k in (n//4,3*n//4):
                p.img.save(SHOTS/(key+'-'+str(round(4*k/n))+'.png'),compress_level=2)
    for k in range(0,len(stills),9):
        subset=stills[k:k+9]
        canvas=Image.new('RGB',(1728,358*((len(subset)+2)//3)+18),'#dce2de')
        d=ImageDraw.Draw(canvas)
        for j,img in enumerate(subset):
            x=12+572*(j%3)
            y=12+358*(j//3)
            canvas.paste(img,(x,y))
            d.text((x+2,y+321),labels[j+k],fill=INK,font=font(21,'mono'))
        canvas.save(SHOTS/f'sheet-{k//9}.png')
    if issues:
        for x,n in issues.items():
            print(x,n)
        raise SystemExit('Review text collisions')
    print('All editorial scenes checked',len(stills))


def cover(d):
    p=Paper()
    p.logo(116,140,105,BLUE)
    p.type(269,178,'Earshot',103,'bold')
    p.type(1810,169,'QNX 8.0',56,'mono',BLUE,'r')
    p.ruleline(114,247,1807,247)
    p.type(103,459,'The AI stopped.',159,'book',INK,maxw=1688)
    p.type(94,682,'Did you hear it?',187,'it',BLUE,maxw=1675)
    when=d.word['marker_s']
    w=1690
    x=113
    p.wave(x,891,w,216,d.waves['crash'][180],when/8.4,active=BLUE,upcoming=INK,progress=False)
    hit=x+w*when/8.4
    p.ruleline(hit,760,hit,1000,'#c94f18',7)
    p.dot(hit,760,14,'#c94f18')
    assert not list(clashes(p))
    p.img.save(MASTER/'Cover.png')
    p.img.resize((1280,720),Image.Resampling.LANCZOS).save(MASTER/'Thumbnail.jpg',quality=96,subsampling=0)


def render(story):
    total=story.data.timeline['frames']
    assert 145<=total/FPS<=177.5
    tmp=OUT/'encode.mp4'
    sound=MASTER/'sound.wav'
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24',
         '-s',f'{W}x{H}','-framerate',str(FPS),'-i','-','-i',str(sound),'-map','0:v','-map','1:a',
         '-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p',
         '-c:v','libx264','-preset','medium','-tune','animation','-crf','15','-threads','4','-g','60',
         '-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
         '-c:a','aac','-ar','48000','-b:a','320k','-movflags','+faststart',
         '-metadata','title=Earshot | The AI stopped. Did you hear it?',
         '-metadata','comment=QNX Global Hackathon. Earshot, a hearing research prototype.',str(tmp)]
    frame=0
    prior=None
    seen=set()
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        try:
            for key,b in story.data.beats.items():
                print(f'{frame:>5d} / {total}   {key}',flush=True)
                assert b['start']==frame
                n=b['frames']
                blend=key in ('fit','guest','load','stress','limit','score','credits')
                for k in range(n):
                    p=story.page(key,k)
                    seen.add(key)
                    issues=list(clashes(p))
                    if issues:
                        raise AssertionError((key,k,issues))
                    out=p.img
                    if blend and k<5 and prior:
                        out=Image.blend(prior,p.img,ease((k+1)/6))
                    if k==n-1:
                        prior=p.img
                    proc.stdin.write(out.tobytes())
                    frame+=1
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError('Video encoding failed')
    assert frame==total and len(seen)==len(story.data.beats)
    tmp.replace(MASTER/'Earshot.mp4')
    (MASTER/'inputs.json').write_text(json.dumps(story.data.inputs(),indent=2,allow_nan=False)+'\n')
    print('Verified',frame,'frames sent to encoder',sha(MASTER/'Earshot.mp4'))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--movie',action='store_true')
    args=ap.parse_args()
    d=Evidence()
    design=Stories(d)
    cover(d)
    inspect(design)
    if args.movie:
        render(design)
