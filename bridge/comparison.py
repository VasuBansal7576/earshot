"""Sample-aligned monitor of the three recorded Clarity conditions, selected by the QNX phone."""
import argparse,json,signal,threading,urllib.request
from pathlib import Path
import numpy as np
import soundfile as sf
ROOT=Path(__file__).resolve().parents[1]
NAMES={'normal':'c_mix_normal','loss':'a_unaided_msbg','loss_earshot':'b_earshot_msbg'}

class Comparison:
    def __init__(self,scene):
        base=ROOT/'hearing/out/field/empathy'/scene
        if not base.is_dir():
            raise SystemExit("Build the measured clips with make empathy first.")
        items=[sf.read(base/(n+'.wav'),dtype='float32') for n in NAMES.values()]
        self.rate=items[0][1]
        assert all(sr==self.rate for x,sr in items)
        n=min(len(x) for x,sr in items)
        self.x=np.stack([x[:n] for x,sr in items])
        self.x*=min(.4,.18/np.max(np.abs(self.x)))
        self.pos=0
        self.mode=self.previous=0
    def render(self,out):
        n=len(out);idx=np.arange(self.pos,self.pos+n)%self.x.shape[1]
        new=self.mode
        out[:]=self.x[new,idx]
        if new!=self.previous:
            fade=np.linspace(0,1,n)[:,None]
            out[:]=fade*out+(1-fade)*self.x[self.previous,idx]
            self.previous=new
        self.pos=(self.pos+n)%self.x.shape[1]
    def sync(self):
        with urllib.request.urlopen('http://127.0.0.1:7001/stats',timeout=1) as response:
            self.mode=list(NAMES).index(json.load(response)['empathy'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--scene',default='cafe',choices=['cafe','home_alone','kitchen','park','street','talk_with_friend'])
    p.add_argument('--check',action='store_true')
    a=p.parse_args()
    c=Comparison(a.scene);c.sync()
    if a.check:
        out=np.empty((512,2),np.float32)
        for i in range(3):
            c.mode=i;c.render(out);c.render(out)
            assert np.allclose(out,c.x[i,c.pos-512:c.pos])
        print('All three paths matched their recorded source at the same playback offset.')
    else:
        import sounddevice as sd
        stop=threading.Event()
        print('Recorded QNX scene · moderate profile · Fit tab selects the simulation. Ctrl+C stops playback.')
        with sd.OutputStream(samplerate=c.rate,channels=2,blocksize=512,callback=lambda out,*args:c.render(out)):
            try:
                while not stop.wait(.12):c.sync()
            except KeyboardInterrupt:pass
