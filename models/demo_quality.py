#!/usr/bin/env python3
"""Three 10s demos; permissive sources, real CIPIC filters, causal AGC + NN state."""
import argparse,io,json,tarfile,subprocess,math
from pathlib import Path
import numpy as np,soundfile as sf,torch,sofa
from common import *
from agc import SlowAGC
from src.datasets.MisophoniaDataset import normalize_to_lufs,get_lufs
from src.datasets.multi_ch_simulator import CIPICSimulator
from src.metrics.tse import Metrics
DATA=ROOT/'downloads/quality/BinauralCuratedDataset_mini'
OUT=ROOT/'out/demo'
def speech_assets():
 groups={};members={}
 with tarfile.open(ROOT/'downloads/test-clean.tar.gz','r:gz') as tar:
  for m in tar:
   if not m.name.endswith('.flac'):continue
   speaker=Path(m.name).parts[-3]
   if speaker not in groups and len(groups)>=3:continue
   if sum(len(a) for a in groups.get(speaker,[]))>=160000:continue
   raw=tar.extractfile(m).read();x,sr=sf.read(io.BytesIO(raw),dtype='float32');assert sr==16000
   groups.setdefault(speaker,[]).append(x);members.setdefault(speaker,[]).append(m.name)
   dest=ROOT/'downloads/quality/demo-speech'/Path(m.name).name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
   if len(groups)==3 and all(sum(len(a) for a in v)>=160000 for v in groups.values()):break
 return [(speaker,np.concatenate(parts)[:160000],members[speaker]) for speaker,parts in groups.items()]

def load_mono(path,duration=10,offset=0):
 x,sr=sf.read(path,dtype='float32',always_2d=True);x=x[:,0]
 import torchaudio
 if sr!=16000:x=torchaudio.functional.resample(torch.from_numpy(x),sr,16000).numpy()
 n=duration*16000
 if len(x)>=n:return x[:n]
 # Short event sources are placed once, not endlessly repeated.
 start=min(int(offset*16000),n-len(x));return np.pad(x,(start,n-len(x)-start))
def main():
 p=argparse.ArgumentParser();p.add_argument('--checkpoint',default='best');p.add_argument('--model',choices=['big','big5'],default='big');p.add_argument('--target-rms',type=float);a=p.parse_args()
 torch.set_num_threads(1);torch.set_num_interop_threads(1);OUT.mkdir(exist_ok=True)
 tuning=ROOT/'out/quality/agc-tuning.json'
 target=json.loads(tuning.read_text())['selected_target_rms'] if tuning.exists() else json.loads((ROOT/'out/quality/agc-policy.json').read_text())['target_rms']
 if a.target_rms is not None:target=a.target_rms
 m=load_model(a.model,a.checkpoint);step=StreamingStep(m,direct=True);e=torch.zeros(1,20);e[0,17]=1
 if a.model=='big5':e[0,16]=1
 output_channel=1 if a.model=='big5' else 0
 speech=speech_assets();info=[]
 background=[DATA/'bg_scaper_fmt/test/Air conditioning/fsd50k_17769.wav',DATA/'bg_scaper_fmt/test/Car passing by/fsd50k_336757.wav',DATA/'bg_scaper_fmt/test/Applause/fsd50k_119023.wav']
 subject=['subject_040.sofa','subject_119.sofa','subject_158.sofa'];titles=['office','street','applause']
 ambient=load_mono(DATA/'bg_scaper_fmt/test/Air conditioning/fsd50k_17769.wav');alarm=load_mono(ROOT/'downloads/quality/fsd50k_371179.wav',offset=2)
 sim=CIPICSimulator(str(DATA/'hrtf/CIPIC/test_hrtf.txt'),16000)
 meta=json.loads((ROOT/'downloads/quality/FSD50K-eval_clips_info_FSD50K.json').read_text())
 for j,((speaker,voice,members),bgfile,sub,title) in enumerate(zip(speech,background,subject,titles),1):
  # Use predeclared front speech position for clarity; no search over directions or examples.
  mono=[voice,alarm,load_mono(bgfile,offset=.5),ambient]
  mono=[normalize_to_lufs(x,16000,l)[0] for x,l in zip(mono,[-40,-40,-45,-50])]
  db=sofa.Database.open(str(DATA/'hrtf/CIPIC'/sub))
  try:stems=[sim._convolve(x,db,idx) for x,idx in zip(mono,[608,900,300,100])]
  finally:db.close()
  mix=np.sum(stems,axis=0).T.astype('float32');truth=stems[0].mean(axis=0).astype('float32')
  # A fixed mic sensitivity converts low-level synthesis to typical playback range.
  mic_gain=20.;mic=mix*mic_gain;agc=SlowAGC(target);state=step.initial();ys=[];gains=[];processed_blocks=[]
  n=len(mix);padded=np.pad(mic,((0,96-n%96+96),(0,0)))
  with torch.no_grad():
   for start in range(0,len(padded)-95,96):
    x,g=agc.process(padded[start:start+96]);gains.extend([g]*96);processed_blocks.append(x)
    y=step(torch.from_numpy(x.T.copy())[None],e,*state);state=y[1:];ys.append(y[0].numpy())
  # Existing model delay is 64 samples. Inverse gain follows source timestamps.
  y=np.concatenate(ys,axis=-1)[0,output_channel,64:64+n]/np.asarray(gains[:n],dtype='float32')/mic_gain
  # Original Net with 64 zeros prepended uses exactly the streaming STFT grid.
  processed=np.concatenate(processed_blocks)[:n]
  with torch.no_grad():
   offline=m({'mixture':torch.from_numpy(np.pad(processed,((64,0),(0,0))).T.copy())[None],'embedding':e})['output'][0,output_channel,64:64+n].numpy()/np.asarray(gains[:n],dtype='float32')/mic_gain
  stream_error=float(np.max(np.abs(y-offline)))
  assert stream_error<1e-4,stream_error
  speech_stereo=np.repeat(y[:,None],2,axis=1)
  remixed=speech_stereo+.1*(mix-speech_stereo)
  # Common playback gain for A/B/C, never independent output normalisation.
  master=.85/max(float(np.max(np.abs(z))) for z in [mix,speech_stereo,remixed])
  folder=OUT/f'{j:02}_{title}';folder.mkdir(exist_ok=True)
  files={}
  for name,wave in [('input_mix',mix),('speech_only',speech_stereo),('speech_plus_residual_minus20db',remixed)]:
   wav=folder/(name+'.wav');mp3=folder/(name+'.mp3');sf.write(wav,wave*master,16000,subtype='PCM_24')
   subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(wav),'-ar','44100','-codec:a','libmp3lame','-b:a','192k',str(mp3)],check=True)
   files[name]={'wav':str(wav.relative_to(ROOT)),'mp3':str(mp3.relative_to(ROOT))}
  sf.write(folder/'reference_speech.wav',truth*master,16000,subtype='PCM_24')
  baseline=torch.from_numpy(mix.mean(1).copy())[None,None];gt=torch.from_numpy(truth)[None,None];est=torch.from_numpy(y.copy())[None,None]
  scores={name:float(Metrics(name)(est,gt,baseline)) for name in ['snr_i','si_snr_i','si_sdr_i']}
  used=['17769',bgfile.stem.replace('fsd50k_',''),'371179']
  row={'demo':j,'title':title,'checkpoint':a.checkpoint,'model':a.model,'embedding_indices':torch.where(e[0]>0)[0].tolist(),'speech_output_channel':output_channel,'duration_s':10,'speech_members':members,'speaker':speaker,'spatialization':{'subject':sub,'indices':[608,900,300,100],'speech_direction':'predeclared frontal index 608'},'lufs_before_hrtf':[-40,-40,-45,-50],'mic_gain':mic_gain,'agc_target_rms':target,'master_gain_for_all_three':master,'stream_vs_original_upstream_max_abs':stream_error,'remix_formula':'estimated_speech + 0.1*(original_stereo_mix-estimated_speech_dual_mono)','scores':scores,'files':files,'licences':{'speech':'LibriSpeech CC BY 4.0, Vassil Panayotov 2014','hrtf':'CIPIC UC Regents permission notice retained, not public domain','FSD50K':{fid:meta[fid] for fid in sorted(set(used))}}}
  (folder/'metadata.json').write_text(json.dumps(row,indent=2));info.append(row);print(json.dumps({'demo':j,'title':title,**scores}),flush=True)
 (OUT/'manifest.json').write_text(json.dumps(info,indent=2))
if __name__=='__main__':main()
