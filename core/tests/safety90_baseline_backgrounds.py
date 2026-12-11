"""Compare saved baseline on the same expanded DEV-only background pool."""
from pathlib import Path
import subprocess,ctypes as C,json,hashlib
import numpy as np
import soundfile as sf
CORE=Path(__file__).resolve().parents[1];OUT=CORE/'out/safety90';BASE=OUT/'baseline'
(BASE/'bridge.c').write_text('''#include "safety.h"
static Safety state;
void baseline_reset(void){safety_state_init(&state,0);}
void baseline_process(const float *in,int blocks,int *active){for(int b=0;b<blocks;b++)active[b]=safety_state_process(&state,in+b*192).active;}
''')
subprocess.run(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-I'+str(CORE),'-shared','-fPIC',str(BASE/'safety.c'),str(BASE/'bridge.c'),'-lm','-o',str(BASE/'baseline.dylib')],check=True)
lib=C.CDLL(str(BASE/'baseline.dylib'));F=np.ctypeslib.ndpointer(np.float32,flags='C_CONTIGUOUS');I=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS');lib.baseline_process.argtypes=[F,C.c_int,I];lib.baseline_reset()
paths=sorted((OUT/'dev_backgrounds').glob('*/scene.json'));remaining=16000*3600;index=0;last=0;false=0;active_count=0
while remaining:
 p=paths[index%len(paths)];audio,sr=sf.read(p.parent/'mix_binaural.wav',dtype='float32',always_2d=True);assert sr==16000;audio=np.ascontiguousarray(audio[:remaining]);active=np.zeros(len(audio)//96,np.int32);lib.baseline_process(audio,len(active),active)
 false+=int(np.count_nonzero(np.diff(np.r_[last,active])==1));last=int(active[-1]);active_count+=int(active.sum());remaining-=len(audio);index+=1
result={'original_baseline_source_sha256':hashlib.sha256((BASE/'safety.c').read_bytes()).hexdigest(),'scenes':len(paths),'duration_s':3600,'false_alarms_per_hour':false,'false_active_s':active_count*.006,'purpose':'Saved baseline on same expanded development background audio; no held-out used'}
(OUT/'baseline_expanded206.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
