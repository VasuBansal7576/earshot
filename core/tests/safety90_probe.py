"""DEV ONLY host instrumentation of an exact safety.c copy; never scores holdout."""
from pathlib import Path
import subprocess,ctypes as C,json
import numpy as np
import soundfile as sf
CORE=Path(__file__).resolve().parents[1];OUT=CORE/'out/safety90';ROOT=CORE.parent
s=(CORE/'safety.c').read_text().replace('#include <string.h>','#include <string.h>\nstatic int diagnostic_reason;\nint safety_probe_reason(void){return diagnostic_reason;}')
s=s.replace('SafetyResult safety_state_process(Safety *s, const float *in) {','SafetyResult safety_state_process(Safety *s, const float *in) {\n    diagnostic_reason=0;')
start=s.index('    for (int a = 0; a <= 10; a++)');end=s.index('/* Two half-second',start)
p=s[start:end].replace('return 1;','{diagnostic_reason=101;return 1;}',1)
p=p.replace('''if (slow_glide(&s->tracks[t], s->track_pos) ||
                track_window(&s->tracks[t], s->track_pos, 64) ||
                track_window(&s->tracks[t], s->track_pos, 128))
                return 1;''','''{
            if(slow_glide(&s->tracks[t],s->track_pos)){diagnostic_reason=102;return 1;}
            if(track_window(&s->tracks[t],s->track_pos,64)){diagnostic_reason=103;return 1;}
            if(track_window(&s->tracks[t],s->track_pos,128)){diagnostic_reason=104;return 1;}
        }''')
s=s[:start]+p+s[end:]
s=s.replace('''if (count > 175 && smooth > count * .85 && hi - lo > 155 && hi - lo < 1100 && turns < 16)
        detected = SAFETY_SIREN;''','''if (count > 175 && smooth > count * .85 && hi - lo > 155 && hi - lo < 1100 && turns < 16){detected = SAFETY_SIREN;diagnostic_reason=201;}''')
s=s.replace('''if (smoke_fast(s))
        fast = SAFETY_SMOKE_T3;''','''if(smoke_fast(s)){fast=SAFETY_SMOKE_T3;diagnostic_reason=301;}''')
s=s.replace('''if (alarm_template(s, 0))
        detected = SAFETY_SMOKE_T3;''','''if(alarm_template(s,0)){detected=SAFETY_SMOKE_T3;diagnostic_reason=401;}''')
s=s.replace('''if (alarm_template(s, 1))
        detected = SAFETY_CO_T4;''','''if(alarm_template(s,1)){detected=SAFETY_CO_T4;diagnostic_reason=501;}''')
(OUT/'probe_safety.c').write_text(s)
(OUT/'probe_bridge.c').write_text('''#include "safety.h"
static Safety detector;
int safety_probe_reason(void);
void probe_reset(void){safety_state_init(&detector,0);}
void probe_process(const float *audio,int blocks,int *classes,int *active,int *reason){
 for(int b=0;b<blocks;b++){SafetyResult r=safety_state_process(&detector,audio+b*ES_SAMPLES);classes[b]=r.class_id;active[b]=r.active;reason[b]=safety_probe_reason();}}
''')
subprocess.run(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-I'+str(CORE),'-shared','-fPIC',str(OUT/'probe_safety.c'),str(OUT/'probe_bridge.c'),'-lm','-o',str(OUT/'probe.dylib')],check=True)
lib=C.CDLL(str(OUT/'probe.dylib'));F=np.ctypeslib.ndpointer(np.float32,flags='C_CONTIGUOUS');I=np.ctypeslib.ndpointer(np.int32,flags='C_CONTIGUOUS');lib.probe_process.argtypes=[F,C.c_int,I,I,I]
lib.probe_reset();last=0;frames=0;episodes=[];paths=sorted((OUT/'dev_backgrounds').glob('*/scene.json'))
for index in range(600):
 p=paths[index%len(paths)];audio,sr=sf.read(p.parent/'mix_binaural.wav',dtype='float32',always_2d=True);n=len(audio)//96
 classes=np.zeros(n,np.int32);active=classes.copy();reason=classes.copy();lib.probe_process(audio,n,classes,active,reason)
 rises=np.flatnonzero(np.diff(np.r_[last,active])==1)
 episodes.extend({'scene':p.parent.name,'time_s':frames/16000+(int(b)+1)*.006,'reason':int(reason[b]),'class':int(classes[b])} for b in rises)
 last=int(active[-1]);frames+=len(audio)
(OUT/'development_probe.json').write_text(json.dumps(episodes,indent=2)+'\n')
from collections import Counter
print('False alert reasons',Counter(e['reason'] for e in episodes))
for e in episodes[:len(episodes)//3]:print(e)
