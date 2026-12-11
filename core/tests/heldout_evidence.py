"""Verify cached held-out evidence. Never open held-out audio or rescore it.
The safety90 task explicitly permits exactly one final held-out score.
"""
from pathlib import Path
import hashlib,json,subprocess,sys
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent
protocol_path=CORE/'validation/safety90/protocol.json'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if protocol_path.exists():
    protocol=json.loads(protocol_path.read_text());outcome_path=CORE/'validation/safety90/outcome.json'
    if not outcome_path.exists():raise SystemExit('Safety tuning is active: held-out scoring is forbidden; use the unit/development targets.')
    outcome=json.loads(outcome_path.read_text())
    if outcome['promoted']:
        freeze=json.loads((CORE/'validation/safety90/final_freeze.json').read_text())
        for relative,expected in freeze['files'].items():assert sha(ROOT/relative)==expected,f'Frozen candidate changed: {relative}'
        record_path=CORE/'validation/safety90/final_heldout.json';record=json.loads(record_path.read_text());assert sha(record_path)==outcome['heldout_record_sha256']
        assert protocol['heldout_scores_used']==1
        s=record['summary'];print(f'cached single held-out score: detected={s["detected_correct_class"]}/500 false_alerts_per_hour={s["false_alarms_per_hour"]}; no rescore',flush=True)
    else:
        for relative in ['core/safety.c','core/safety.h']:
            assert sha(ROOT/relative)==protocol['baseline_sha256'][relative],f'Rollback source mismatch: {relative}'
        print('candidate not promoted; original detector restored. Published baseline held-out result remains 500/500, 19 false alerts/hour. No rescore.',flush=True)
else:
    # Historical setup before the new one-score policy exists.
    subprocess.run([sys.executable,str(CORE/'tests/evaluate.py'),'--scene-root',str(CORE/'out/heldout_scenes'),'--seed','20360107','--tag','heldout','--safety-only','--verify-freeze',str(CORE/'out/detector_freeze.json')],check=True)
