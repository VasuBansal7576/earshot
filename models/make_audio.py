#!/usr/bin/env python3
"""Create deterministic binaural speech/noise mixture; render actual model outputs."""
import argparse,tarfile,json
import numpy as np,soundfile as sf,torch
from scipy.signal import lfilter
from common import *
def prepare():
 archive=ROOT/'downloads'/'test-clean.tar.gz';parts=[];used=[]
 with tarfile.open(archive,'r:gz') as tar:
  for member in tar:
   if member.name.endswith(('.TXT','.txt')) and member.name.count('/')==1:
    (ROOT/'downloads'/Path(member.name).name).write_bytes(tar.extractfile(member).read())
   if member.name.endswith('.flac') and sum(len(p) for p in parts)<12*16000:
    raw=tar.extractfile(member).read();(ROOT/'downloads'/Path(member.name).name).write_bytes(raw)
    import io
    x,sr=sf.read(io.BytesIO(raw),dtype='float32');assert sr==16000;parts.append(x);used.append(member.name)
 x=np.concatenate(parts)[:12*16000];x=x/(np.sqrt(np.mean(x*x))+1e-9)
 rng=np.random.default_rng(20261211);n=lfilter([1],[1,-.95],rng.standard_normal(len(x))).astype('float32');n/=np.sqrt(np.mean(n*n))
 t=np.arange(len(x))/16000;phase=2*np.pi*(950*t-350*np.cos(2*np.pi*.65*t)/(2*np.pi*.65));siren=(np.sin(phase)+.25*np.sin(3*phase)).astype('float32');siren/=np.sqrt(np.mean(siren*siren))
 def delay(v,k):return np.pad(v,(k,0))[:len(v)]
 # Speech 5-sample ITD and right-ear attenuation; noise from opposite side.
 speech=np.stack([x,.78*delay(x,5)],axis=1);noise=np.stack([.65*delay(n,7),n],axis=1)*.55
 alarm=np.stack([.8*delay(siren,3),siren],axis=1)*.3
 mixture=speech+noise+alarm;scale=.85/np.max(np.abs(mixture));mixture*=scale;speech*=scale;noise*=scale;alarm*=scale
 for name,data in [('input_mix',mixture),('reference_speech_binaural',speech),('reference_noise_binaural',noise),('reference_siren_binaural',alarm)]:sf.write(ROOT/'out'/f'{name}.wav',data,16000,subtype='FLOAT')
 info={'source_members':used,'sample_rate':16000,'duration_s':len(x)/16000,'seed':20261211,'spatialization':'synthetic ITD/ILD only, no HRTF or recorded ear microphones','speech_license':'CC BY 4.0, LibriSpeech https://www.openslr.org/12/','noise_license':'generated here; CC0 dedication for generated noise and siren','classes':CLASSES}
 (ROOT/'out'/'audio.json').write_text(json.dumps(info,indent=2));print(json.dumps(info),flush=True)
def render(names):
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 audio,sr=sf.read(ROOT/'out'/'input_mix.wav',dtype='float32',always_2d=True);N=len(audio);audio=np.pad(audio,((0,96),(0,0)))
 metrics=[]
 for name in names:
  m=load_model(name);step=StreamingStep(m,direct=True);st=step.initial();e=embedding(name);ys=[]
  with torch.no_grad():
   for start in range(0,len(audio)-95,96):
    y=step(torch.from_numpy(audio[start:start+96].T.copy())[None],e,*st);ys.append(y[0].numpy());st=y[1:]
  # Streaming adds 64 samples relative to original timestamps; trim once for listening/metrics.
  out=np.concatenate(ys,axis=-1)[0,:,64:64+N].T
  sf.write(ROOT/'out'/f'{name}_separated_pytorch.wav',out,16000,subtype='FLOAT')
  idx=CLASSES.index('speech') if name=='big20' else 4 if name=='big5' else 0
  speech=out[:,idx];sf.write(ROOT/'out'/f'{name}_speech_kept.wav',speech,16000,subtype='FLOAT')
  # A stereo playback convenience duplicates the mono neural estimate; no binaural preservation claim.
  sf.write(ROOT/'out'/f'{name}_speech_kept_dual_mono.wav',np.repeat(speech[:,None],2,axis=1),16000,subtype='FLOAT')
  target,_=sf.read(ROOT/'out'/'reference_speech_binaural.wav',dtype='float32');target=target.mean(axis=1);mix,_=sf.read(ROOT/'out'/'input_mix.wav',dtype='float32');mix=mix.mean(axis=1)
  def snr(y):return float(10*np.log10(np.sum(target.astype('float64')**2)/np.sum((y.astype('float64')-target)**2)))
  r={'model':name,'speech_channel':idx,'channel_classes':CLASSES if name=='big20' else ['alarm_clock','birds_chirping','dog','siren','speech'] if name=='big5' else ['speech'],'reference':'mean of both ears, matching upstream training target','input_snr_db':snr(mix),'output_snr_db':snr(speech),'snri_db':snr(speech)-snr(mix),'peak':float(np.max(np.abs(out))),'finite':bool(np.isfinite(out).all())};metrics.append(r);print(json.dumps(r),flush=True)
 (ROOT/'out'/'audio-results.json').write_text(json.dumps(metrics,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--prepare-only',action='store_true');p.add_argument('--render-only',action='store_true');p.add_argument('--models',nargs='+',default=['small','big','big5','big20']);a=p.parse_args()
 if not a.render_only:prepare()
 if not a.prepare_only:render(a.models)
