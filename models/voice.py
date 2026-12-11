"""Local two-speaker focus and conversation enrollment. Offline, never in the deadline path."""
import argparse,json,sys,time
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from scipy.ndimage import binary_closing,find_objects,label
import onnxruntime as ort
import torch
from torchaudio.compliance.kaldi import fbank
from fetch_voice import DEST, verified

RATE=16000
class Uncertain(ValueError):pass

def session(name):
    path=DEST/name
    if not verified(path):raise RuntimeError('Run models/fetch_voice.py')
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=2
    opts.inter_op_num_threads=1
    return ort.InferenceSession(str(path),opts,providers=['CPUExecutionProvider'])

def normalized(x):
    rms=np.sqrt(np.mean(x*x))
    if not np.isfinite(rms) or rms<1e-5:raise Uncertain('No usable speech')
    return np.asarray(x*(.055/rms),dtype=np.float32)

def mono(path):
    x,sr=sf.read(path,always_2d=True,dtype='float32')
    return resample_poly(x.mean(1),RATE,sr).astype(np.float32)

class Voice:
    def __init__(self):
        torch.set_num_threads(1)
        self.speaker=session('speaker.onnx')
        self.separator=session('sepformer.onnx')
    def embed(self,x):
        if len(x)<RATE*.65:raise Uncertain('Need a longer voice sample')
        # Use the same narrow speech band as the separated candidates.
        x=resample_poly(resample_poly(normalized(x),1,2),2,1)
        features=fbank(torch.from_numpy(x[None]*32768),sample_frequency=RATE,
                       num_mel_bins=80,dither=0,window_type='hamming',use_energy=False)
        features-=features.mean(0,keepdim=True)
        vector=self.speaker.run(None,{'input_features':features.numpy()[None]})[0][0]
        return vector/max(1e-8,np.linalg.norm(vector))
    def separate(self,mix):
        if not RATE*1.5<=len(mix)<=RATE*12:raise Uncertain('Choose 1.5 to 12 seconds')
        x=resample_poly(normalized(mix),1,2)
        x=np.pad(x,(0,(-len(x))%8))
        y=self.separator.run(None,{'mixture':x[None]})[0][0].T
        return [resample_poly(row,2,1)[:len(mix)] for row in y]
    def select(self,sources,reference):
        scores=[float(reference@self.embed(y)) for y in sources]
        selected=int(np.argmax(scores))
        if max(scores)<.50 or abs(scores[0]-scores[1])<.16:
            raise Uncertain('No confident match. Keep the room mix.')
        return normalized(sources[selected]),dict(similarities=scores,selected=selected)
    def partner(self,me,exchange):
        # Split on pauses and cluster speaker turns. Rank by reciprocal adjacency
        # to the wearer. Duration and loudness never increase the score.
        identity=self.embed(me)
        frames=exchange[:len(exchange)//320*320].reshape(-1,320)
        rms=np.sqrt(np.mean(frames**2,axis=1))
        gate=max(.001,float(np.percentile(rms,95))*.065)
        active=binary_closing(rms>gate,structure=np.ones(11))
        clusters=[];turns=[];clips={}
        for (region,) in find_objects(label(active)[0]):
            start,end=region.start*320,region.stop*320
            if end-start<.7*RATE:continue
            clip=exchange[start:end];v=self.embed(clip)
            if v@identity>=.36:who=0
            else:
                sim=[v@c for c in clusters]
                if not sim or max(sim)<.34:clusters.append(v);who=len(clusters)
                else:who=1+int(np.argmax(sim))
            clips.setdefault(who,[]).append(clip)
            turns.append((start/RATE,end/RATE,who))
        points={i:0 for i in clips if i}
        for a,b in zip(turns,turns[1:]):
            if b[0]-a[1]<=1.4 and bool(a[2])!=bool(b[2]):
                points[a[2] or b[2]]+=1
        order=sorted(points,key=points.get,reverse=True)
        if not order or points[order[0]]<2 or (len(order)>1 and points[order[0]]==points[order[1]]):
            raise Uncertain('Need a clearer back-and-forth exchange')
        return self.embed(np.concatenate(clips[order[0]])),dict(turns=turns,links=points,partner=order[0])
    def focus(self,mix,sample,exchange=None):
        reference,detail=(self.embed(sample),{}) if exchange is None else self.partner(sample,exchange)
        out,match=self.select(self.separate(mix),reference)
        return out,{**detail,**match}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mix');p.add_argument('sample');p.add_argument('output');p.add_argument('--exchange')
    a=p.parse_args()
    try:
        out,result=Voice().focus(mono(a.mix),mono(a.sample),mono(a.exchange) if a.exchange else None)
    except Uncertain as e:
        print(str(e),file=sys.stderr);sys.exit(3)
    sf.write(a.output,np.clip(out,-.49,.49),RATE,subtype='FLOAT')
    print(json.dumps(result))
