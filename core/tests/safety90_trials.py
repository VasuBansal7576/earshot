"""Small predeclared DEV-only grid; no held-out input/path is read."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;OUT=CORE/'out/safety90'
protocol=json.loads((CORE/'validation/safety90/protocol.json').read_text())
base=(OUT/'baseline/safety.c').read_text();rows=[]
# Longer windows keep their masking tolerance. Short windows need more
# occupancy/evidence to avoid treating a voiced phoneme as an emergency sweep.
for tag,occupancy,quality in [('a',.80,2.3),('b',.86,2.5),('c',.90,3.0),('d',.86,3.5)]:
 assert datetime.now(timezone.utc)<datetime.fromisoformat(protocol['deadline_utc'])
 assert not (CORE/'validation/safety90/final_freeze.json').exists()
 text=base.replace('count > window * .75','count > window * (window == 64 ? '+str(occupancy)+' : .80)')
 text=text.replace('transitions > window * .62','transitions > window * (window == 64 ? .72 : .70)')
 text=text.replace('quality > count * 2.0','quality > count * (window == 64 ? '+str(quality)+' : 2.3)')
 (CORE/'safety.c').write_text(text);(OUT/('trial_'+tag+'.c')).write_text(text)
 subprocess.run(['make','-C',str(CORE),'out/eval_bridge.dylib'],stdout=(OUT/('trial_'+tag+'_build.log')).open('w'),stderr=subprocess.STDOUT,check=True)
 for suffix,extra in [('dev',['--safety-only']),('expanded',['--background-only','--scene-root',str(OUT/'dev_backgrounds')])]:
  with (OUT/('trial_'+tag+'_'+suffix+'.log')).open('w') as log:
   subprocess.run([str(ROOT/'world/.venv/bin/python'),str(CORE/'tests/safety90_eval.py'),'--tag','trial_'+tag+'_'+suffix,*extra],stdout=log,stderr=subprocess.STDOUT,check=True,env={**__import__('os').environ,'PYTHONDONTWRITEBYTECODE':'1'})
 dev=json.loads((OUT/('trial_'+tag+'_dev_safety_events.json')).read_text())['summary'];bg=json.loads((OUT/('trial_'+tag+'_expanded_backgrounds.json')).read_text())
 row={'trial':tag,'short_occupancy':occupancy,'short_min_quality':quality,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'dev':dev,'expanded_false_per_hour':bg['false_alarms_per_hour']}
 rows.append(row);print(json.dumps(row),flush=True)
 (OUT/'trials.json').write_text(json.dumps(rows,indent=2)+'\n')
