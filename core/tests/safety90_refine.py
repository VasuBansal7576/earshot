"""Additional pre-freeze DEV-only continuity checks and a new DEV event seed."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess,os
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;OUT=CORE/'out/safety90';protocol=json.loads((CORE/'validation/safety90/protocol.json').read_text())
base=(OUT/'trial_b.c').read_text();rows=[]
for tag,reject_jumps in [('e',True),('f',False)]:
 assert datetime.now(timezone.utc)<datetime.fromisoformat(protocol['deadline_utc'])
 assert not (CORE/'validation/safety90/final_freeze.json').exists()
 text=base.replace('jumps < 3','(window == 64 ? jumps == 0 : jumps < 3)') if reject_jumps else base
 # Age is an exact upper bound on valid history samples. Skip only windows
 # that cannot meet their existing count criterion; decisions are unchanged.
 text=text.replace('''if (slow_glide(&s->tracks[t], s->track_pos) ||
                track_window(&s->tracks[t], s->track_pos, 64) ||
                track_window(&s->tracks[t], s->track_pos, 128))''','''if ((s->tracks[t].age>=58&&slow_glide(&s->tracks[t], s->track_pos)) ||
                (s->tracks[t].age>64*.86&&track_window(&s->tracks[t], s->track_pos, 64)) ||
                (s->tracks[t].age>128*.80&&track_window(&s->tracks[t], s->track_pos, 128)))''')
 (CORE/'safety.c').write_text(text);(OUT/('trial_'+tag+'.c')).write_text(text)
 subprocess.run(['make','-C',str(CORE),'out/eval_bridge.dylib'],stdout=(OUT/('trial_'+tag+'_build.log')).open('w'),stderr=subprocess.STDOUT,check=True)
 specs=[('dev',['--safety-only']),('extra_dev',['--safety-only','--seed','20261212']),('expanded',['--background-only','--scene-root',str(OUT/'dev_backgrounds')])]
 for suffix,extra in specs:
  with (OUT/('trial_'+tag+'_'+suffix+'.log')).open('w') as log:
   subprocess.run([str(ROOT/'world/.venv/bin/python'),str(CORE/'tests/safety90_eval.py'),'--tag','trial_'+tag+'_'+suffix,*extra],stdout=log,stderr=subprocess.STDOUT,check=True,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
 dev=json.loads((OUT/('trial_'+tag+'_dev_safety_events.json')).read_text())['summary'];extra=json.loads((OUT/('trial_'+tag+'_extra_dev_safety_events.json')).read_text())['summary'];bg=json.loads((OUT/('trial_'+tag+'_expanded_backgrounds.json')).read_text())
 row={'trial':tag,'reject_short_jumps':reject_jumps,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'dev':dev,'extra_dev':extra,'expanded_false_per_hour':bg['false_alarms_per_hour']}
 rows.append(row);print(json.dumps(row),flush=True);(OUT/'refinement.json').write_text(json.dumps(rows,indent=2)+'\n')
