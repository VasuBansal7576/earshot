"""Promote exactly the frozen one-shot result, or restore the saved detector."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;OUT=CORE/'out/safety90';V=CORE/'validation/safety90'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
p=json.loads((V/'protocol.json').read_text());f=json.loads((V/'final_freeze.json').read_text());record=json.loads((OUT/'final_heldout_safety_events.json').read_text());timing=json.loads((OUT/'candidate_timing.json').read_text())
assert p['heldout_scores_used']==1
for relative,expected in f['files'].items():assert sha(ROOT/relative)==expected,relative
assert record['freeze_sha256']==sha(V/'final_freeze.json')
assert record['bridge_sha256']==f['bridge_sha256']
now=datetime.now(timezone.utc)
checks={'detection':record['summary']['detected_correct_class']>=495,'false_alerts':record['summary']['false_alarms_per_hour']<=10,'call_time':timing['worst_observed_us']<200,'within_timebox':now<datetime.fromisoformat(p['deadline_utc'])}
promoted=all(checks.values())
if not promoted:
 for name in ['safety.c','safety.h']:shutil.copyfile(OUT/'baseline'/name,CORE/name)
 shutil.copyfile(OUT/'baseline/test_safety.c',CORE/'tests/test_safety.c')
for src,dst in [('selected_dev_safety_events.json','development.json'),('selected_extra_dev_safety_events.json','additional_development.json'),('selected_expanded_backgrounds.json','expanded_development.json'),('baseline_expanded206.json','baseline_expanded_development.json'),('final_heldout_safety_events.json','final_heldout.json'),('candidate_timing.json','timing.json'),('trials.json','trials.json'),('refinement.json','refinement.json')]:shutil.copyfile(OUT/src,V/dst)
for src,dst in [('unit_ai.log','unit_ai.log'),('sanitizer.log','sanitizer.log'),('candidate_timing.log','timing.log'),('final_heldout.log','heldout.log')]:shutil.copyfile(OUT/src,V/dst)
for name in ['safety.c','safety.h','test_safety.c']:shutil.copyfile(OUT/'baseline'/name,V/('baseline_'+name+'.txt'))
outcome={'promoted':promoted,'checks':checks,'finished_utc':now.isoformat(),'elapsed_seconds':(now-datetime.fromisoformat(p['start_utc'])).total_seconds(),'heldout_scores_used':p['heldout_scores_used'],'freeze_sha256':sha(V/'final_freeze.json'),'heldout_record_sha256':sha(V/'final_heldout.json'),'source_sha256':{name:sha(CORE/name) for name in ['safety.c','safety.h']},'heldout_summary':record['summary'],'timing':timing}
(V/'outcome.json').write_text(json.dumps(outcome,indent=2)+'\n');p['status']='promoted' if promoted else 'reverted';p['finished_utc']=now.isoformat();p['elapsed_seconds']=outcome['elapsed_seconds'];(V/'protocol.json').write_text(json.dumps(p,indent=2)+'\n')
print(json.dumps({'promoted':promoted,'checks':checks,'elapsed_minutes':outcome['elapsed_seconds']/60,'heldout_detected':record['summary']['detected_correct_class'],'heldout_false_per_hour':record['summary']['false_alarms_per_hour'],'worst_observed_us':timing['worst_observed_us']},indent=2))
