"""Deliberate development->holdout boundary. Run once before held-out generation."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib,json,subprocess
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent
path=CORE/'out/detector_freeze.json'
if path.exists():raise SystemExit('Freeze already exists; do not refreeze after observing held-out results.')
files=[*CORE.glob('*.c'),*CORE.glob('*.h'),CORE/'Makefile',CORE/'tests/eval_bridge.c',CORE/'tests/evaluate.py',CORE/'tests/make_heldout.py']
files += [ROOT/'world'/name for name in ['synth.py','scenes.py','sources.py','spatial.py']]
record={'frozen_utc':datetime.now(timezone.utc).isoformat(),'development_event_seed':20261211,'heldout_event_seed':20360107,'heldout_background_seeds':[900000,900065],'heldout_scene_count':66,'heldout_seen_before_freeze':False,'compiler_flags':'-std=c11 -O2 -Wall -Wextra -Werror -pedantic','compiler':subprocess.check_output(['clang','--version'],text=True).strip(),'files':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))},'bridge_sha256_on_freeze_host':hashlib.sha256((CORE/'out/eval_bridge.dylib').read_bytes()).hexdigest()}
path.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
