"""One-way threshold freeze after DEV-only selection; held-out still unscored."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;OUT=CORE/'out/safety90';V=CORE/'validation/safety90'
protocol=json.loads((V/'protocol.json').read_text());assert protocol['heldout_scores_used']==0
assert datetime.now(timezone.utc)<datetime.fromisoformat(protocol['deadline_utc'])
path=V/'final_freeze.json';assert not path.exists(),'Never refreeze after looking at heldout'
dev=json.loads((OUT/'selected_dev_safety_events.json').read_text());extra=json.loads((OUT/'selected_extra_dev_safety_events.json').read_text());bg=json.loads((OUT/'selected_expanded_backgrounds.json').read_text());timing=json.loads((OUT/'candidate_timing.json').read_text())
assert dev['summary']['detected_correct_class']>=497 and extra['summary']['detected_correct_class']>=495
assert dev['summary']['false_alarms_per_hour']<=10 and bg['false_alarms_per_hour']<=10
assert timing['worst_observed_us']<200
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files=[CORE/'safety.c',CORE/'safety.h',CORE/'common.h',CORE/'adapter.c',CORE/'adapter.h',CORE/'Makefile',CORE/'tests/safety90_eval.py',CORE/'tests/eval_bridge.c',CORE/'tests/bench_safety.c',CORE/'tests/test_safety.c',CORE/'tests/heldout_evidence.py',ROOT/'qnx/include/safety_engine.h',ROOT/'world/synth.py']
for name in ['core/adapter.c','core/adapter.h','qnx/include/safety_engine.h']:assert sha(ROOT/name)==protocol['baseline_sha256'][name]
record={'frozen_utc':datetime.now(timezone.utc).isoformat(),'selection':'trial e: stronger short/long ridge continuity; no abrupt jumps in short sweep; exact rolling-window count cache','files':{str(p.relative_to(ROOT)):sha(p) for p in files},'bridge_sha256':sha(CORE/'out/eval_bridge.dylib'),'compiler_flags':'-std=c11 -O2 -Wall -Wextra -Werror -pedantic','compiler':subprocess.check_output(['clang','--version'],text=True).strip(),'dev_seed':20261211,'additional_dev_seed':20261212,'final_heldout_seed':20360107,'timing':timing,'development_before_freeze':{'main':dev['summary'],'extra':extra['summary'],'expanded_background_false_per_hour':bg['false_alarms_per_hour']},'heldout_seen_this_task_before_freeze':False}
path.write_text(json.dumps(record,indent=2)+'\n');protocol['status']='frozen_for_single_final_score';protocol['frozen_utc']=record['frozen_utc'];(V/'protocol.json').write_text(json.dumps(protocol,indent=2)+'\n');print('Frozen before single final held-out score',record['frozen_utc'])
