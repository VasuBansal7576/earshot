"""Keep the original detector freeze; audit an authorized output-chain-only fix.
No revision of safety, common math, world data generation or the host DSP entry
point is permitted. The small explicit list below is unrelated to detection.
"""
import hashlib,json
from pathlib import Path
OUTPUT_ONLY={
    'core/pipeline.c','core/pipeline.h','core/limiter.c','core/limiter.h',
    'core/Makefile','core/tests/evaluate.py','core/tests/make_heldout.py',
}
def verify_frozen(root:Path,path:Path):
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    frozen=json.loads(path.read_text());scope_path=root/'core/validation/pipeline_fix_scope.json'
    scope=json.loads(scope_path.read_text()) if scope_path.exists() else None
    if scope:
        assert scope['original_freeze_sha256']==sha(path),'Wrong historical freeze'
        assert set(scope['revised_frozen_files']).issubset(OUTPUT_ONLY),'Detector changes cannot be authorized here'
        for relative,expected in scope['revision_file_sha256'].items():
            assert sha(root/relative)==expected,f'Output-fix evidence changed: {relative}'
    revised=[]
    for relative,expected in frozen['files'].items():
        actual=sha(root/relative)
        if actual!=expected:
            assert scope and relative in OUTPUT_ONLY and scope['revised_frozen_files'].get(relative)==actual,f'Frozen detector/harness file changed: {relative}'
            revised.append(relative)
    if revised:print('freeze: detector thresholds/data unchanged; audited output-chain revision: '+', '.join(revised),flush=True)
    return frozen
