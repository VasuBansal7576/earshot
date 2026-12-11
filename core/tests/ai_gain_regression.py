"""Real restored PyTorch BIG output through the public QNX adapter ABI."""
from pathlib import Path
import argparse,ctypes as C,hashlib,json
import numpy as np
from scipy import signal
import soundfile as sf
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;OUT=CORE/'out'
p=argparse.ArgumentParser();p.add_argument('--baseline-only',action='store_true');p.add_argument('--native-render',action='store_true');args=p.parse_args()
class Config(C.Structure):_fields_=[('speech_db',C.c_float),('rest_db',C.c_float),('ceiling_dbfs',C.c_float),('fit_profile',C.c_char*16)]
class Stats(C.Structure):_fields_=[('input_rms',C.c_float),('output_rms',C.c_float),('peak',C.c_float),('gain_reduction_db',C.c_float),('ladder_step',C.c_int),('safety_class',C.c_int),('clamped',C.c_int)]
lib=C.CDLL(str(OUT/'libearshot_core.dylib'));F=np.ctypeslib.ndpointer(np.float32,flags='C_CONTIGUOUS');D=np.ctypeslib.ndpointer(np.float64,flags='C_CONTIGUOUS')
lib.pipeline_init.argtypes=[C.POINTER(Config)];lib.pipeline_process.argtypes=[F,F,C.c_int,C.c_int,F,C.POINTER(Stats)];lib.pipeline_init.restype=None;lib.pipeline_process.restype=None
ref=ROOT/'models/ref_vectors/big-last';manifest=json.loads((ref/'manifest.json').read_text())
for name in ['input','output']:
 f=manifest['files'][name];assert hashlib.sha256((ref/f['file']).read_bytes()).hexdigest()==f['sha256']
raw=np.fromfile(ref/'input.f32',dtype='<f4').reshape(-1,2,96).transpose(0,2,1).copy()
ai=np.fromfile(ref/'output.f32',dtype='<f4').reshape(-1,96).copy()
N=10000;idx=np.arange(N)%len(raw);scale=1.0 if args.native_render else .001;raw=np.ascontiguousarray(raw[idx]*scale);ai=np.ascontiguousarray(ai[idx]*scale)
aligned=np.pad(raw.reshape(-1,2),((64,0),(0,0)))[:N*96].reshape(N,96,2)
def gain_frames(db):
 n=np.arange(1,N+1);end=np.minimum(n*.5,db) if db>=0 else np.maximum(-n*.5,db)
 previous=np.r_[0,end[:-1]];a=10**(previous/20);b=10**(end/20)
 return a[:,None]+(b-a)[:,None]*((np.arange(96)+1)/96)
def run(speech,rest,profile):
 config=Config(speech,rest,-6,profile.encode());lib.pipeline_init(C.byref(config));output=np.empty_like(raw);stats=Stats();gr=np.zeros(N)
 for n in range(N):
  lib.pipeline_process(raw[n],ai[n],2,0,output[n],C.byref(stats));gr[n]=stats.gain_reduction_db
 expected=(gain_frames(speech)[:,:,None]*ai[:,:,None]+gain_frames(rest)[:,:,None]*(aligned.astype(float)-ai[:,:,None]))
 t=np.arange(96)/95;expected[0]=np.sin(t*np.pi/2)[:,None]*expected[0]+np.cos(t*np.pi/2)[:,None]*aligned[0]
 return output,expected,gr
if args.native_render:
 output,expected,gr=run(6,-20,'normal')
 peaks=np.max(np.abs(expected),axis=(1,2));gains=np.minimum(1,10**(-6/20)/np.maximum(peaks,1e-300));limited=expected*gains[:,None,None]
 error=float(np.max(np.abs(output-limited)));expected_gr=np.maximum(0,20*np.log10(np.maximum(peaks,1e-300)/10**(-6/20)))
 rms=lambda x:float(np.sqrt(np.mean(x.astype(float)**2)))
 row={'blocks':N,'native_level':True,'max_abs_sample_error':error,'max_gr_error_db':float(np.max(np.abs(gr-expected_gr))),'peak':float(np.max(np.abs(output))),'first_1000_rms_dbfs':20*np.log10(rms(output[:1000])),'last_1000_rms_dbfs':20*np.log10(rms(output[-1000:])),'block_500_output_dbfs':20*np.log10(rms(output[499])),'block_500_gr_db':float(gr[499]),'over_ceiling_blocks':int(np.count_nonzero(peaks>10**(-6/20)))}
 assert error<1e-5 and row['max_gr_error_db']<1e-4,row
 sf.write(OUT/'big_real_ai_cafe_fixed.wav',output.reshape(-1,2),16000,subtype='FLOAT')
 (OUT/'ai_native_render.json').write_text(json.dumps(row,indent=2)+'\n');print('NATIVE '+json.dumps(row),flush=True);raise SystemExit(0)
if args.baseline_only:
 output,expected,gr=run(6,-20,'normal');actual=np.sqrt(np.mean(output.astype(float)**2,axis=(1,2)));wanted=np.sqrt(np.mean(expected**2,axis=(1,2)))
 row={'source':'models/ref_vectors/big-last/{input,output}.f32','blocks':N,'mixer_db':[6,-20],'fit':'normal','scale':.001,'expected_peak':float(np.max(np.abs(expected))),'block_500_output_dbfs':float(20*np.log10(max(actual[499],1e-300))),'block_500_expected_dbfs':float(20*np.log10(max(wanted[499],1e-300))),'block_500_gr_db':float(gr[499]),'final_gr_db':float(gr[-1])}
 (OUT/'ai_ratchet_before.json').write_text(json.dumps(row,indent=2)+'\n');print('BEFORE '+json.dumps(row),flush=True);raise SystemExit(0)
# Each profile's FIR is independently applied to the analytic stereo mix using
# scipy lfilter. These quiet inputs never reach the compressor threshold.
bridge=C.CDLL(str(OUT/'eval_bridge.dylib'));bridge.eval_fit_gains.argtypes=[D,D,D,D];bridge.eval_fit_gains.restype=None
profiles=json.loads((ROOT/'hearing/nalr_gains.json').read_text())['profiles'];taps={}
for profile in ['mild','moderate','sloping_hf']:
 taps[profile]=[]
 for ear in ['left','right']:
  h=np.empty(221);g=np.empty(6);response=np.empty(6);hl=np.array(profiles[profile][ear]['hl_db_at_bands'],np.float64);bridge.eval_fit_gains(hl,g,response,h);taps[profile].append(h)
results=[]
for name,speech,rest in [('cafe',6,-20),('street',3,-24),('focus',8,-60),('home',4,-6),('raw',0,0)]:
 for profile in ['normal','mild','moderate','sloping_hf']:
  output,expected,gr=run(speech,rest,profile)
  if profile!='normal':expected=np.stack([signal.lfilter(taps[profile][e],[1],expected.reshape(-1,2)[:,e]) for e in range(2)],axis=1).reshape(N,96,2)
  actual=np.sqrt(np.mean(output.astype(float)**2,axis=(1,2)));wanted=np.sqrt(np.mean(expected**2,axis=(1,2)));valid=wanted>1e-12
  error=20*np.log10(np.maximum(actual[valid],1e-300)/wanted[valid]);maximum=float(np.max(np.abs(error)))
  row={'preset':name,'profile':profile,'blocks':N,'max_abs_block_rms_error_db':maximum,'max_gr_db':float(gr.max()),'expected_peak':float(np.max(np.abs(expected))),'last_1000_rms_dbfs':float(20*np.log10(max(np.sqrt(np.mean(output[-1000:].astype(float)**2)),1e-300)))}
  # Same live mode/configuration: silence, then real speech. Include the
  # 64-frame alignment and FIR response in the reference, not a fade reset.
  stats=Stats();zero=np.zeros((96,2),np.float32);zero_ai=np.zeros(96,np.float32)
  for k in range(100):lib.pipeline_process(zero,zero_ai,2,0,zero.copy(),C.byref(stats))
  resumed=np.empty_like(raw[:20]);resume_gr=[]
  for k in range(20):
   lib.pipeline_process(raw[k],ai[k],2,0,resumed[k],C.byref(stats));resume_gr.append(stats.gain_reduction_db)
  delayed=np.pad(raw[:20].reshape(-1,2),((64,0),(0,0)))[:20*96].reshape(20,96,2)
  resume_expected=10**(speech/20)*ai[:20,:,None]+10**(rest/20)*(delayed.astype(float)-ai[:20,:,None])
  if profile!='normal':resume_expected=np.stack([signal.lfilter(taps[profile][e],[1],resume_expected.reshape(-1,2)[:,e]) for e in range(2)],axis=1).reshape(20,96,2)
  rr=np.sqrt(np.mean(resumed.astype(float)**2,axis=(1,2)));re=np.sqrt(np.mean(resume_expected**2,axis=(1,2)));rv=re>1e-12
  resume_error=float(np.max(np.abs(20*np.log10(np.maximum(rr[rv],1e-300)/re[rv]))))
  assert resume_error<=3,(name,profile,resume_error)
  assert max(resume_gr)==0,(name,profile,resume_gr)
  first_expected=int(np.flatnonzero(re>1e-12)[0]);first_actual=int(np.flatnonzero(rr>1e-12)[0]);assert first_actual==first_expected
  row['silence_resume_max_rms_error_db']=resume_error;row['first_resume_signal_block']=first_actual
  results.append(row);print(json.dumps(row),flush=True)
  assert row['expected_peak']<10**(-6/20),row
  assert maximum<=3,row
  assert np.max(np.abs(gr))<1e-6,row
(OUT/'ai_gain_regression.json').write_text(json.dumps({'source_manifest_sha256':hashlib.sha256((ref/'manifest.json').read_bytes()).hexdigest(),'input_sha256':manifest['files']['input']['sha256'],'restored_ai_sha256':manifest['files']['output']['sha256'],'cases':results},indent=2)+'\n')
print(f'AI real-output regression PASS cases={len(results)} blocks_per_case={N} max_rms_error_db={max(x["max_abs_block_rms_error_db"] for x in results):.9g} max_gr_db={max(x["max_gr_db"] for x in results):.9g}',flush=True)
