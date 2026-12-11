"""Generate new seed/scene-disjoint kitchen and park scenes, only in core/out.
Run AFTER the detector freeze. Shared source recordings/HRTFs are declared;
this is scene/seed holdout, not a speaker, asset, or synthesis-family holdout.
"""
from pathlib import Path
import hashlib, json, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[2];CORE=ROOT/'core'
sys.path.insert(0,str(ROOT/'world'))
from scenes import generate_scene, SourceLibrary, CipicHRTF
lib=SourceLibrary(ROOT/'world')
hrtf=[CipicHRTF.load(p,target_sr=16000) for p in sorted((ROOT/'world/assets/cipic').glob('hrir_*.mat'))]
assert (CORE/'out/detector_freeze.json').exists(),'Freeze detector before generating held-out scenes'
frozen=json.loads((CORE/'out/detector_freeze.json').read_text())
for relative,expected in frozen['files'].items():
    assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==expected, f'Frozen source changed: {relative}'
rows=[]
for i in range(66):
    seed=900000+i;recipe=['kitchen','park'][i%2];name=f'heldout_{seed}_{recipe}';out=CORE/'out/heldout_scenes'/name
    if (out/'scene.json').exists():meta=json.loads((out/'scene.json').read_text())
    else:meta=generate_scene(recipe,seed,6.0,out,lib,hrtf[i%len(hrtf)],name,-21.0)
    assert not any(any(tag in json.dumps(s).lower() for tag in ['siren','alarm','danger_','car_horn']) for s in meta['sources'])
    rows.append({'scene':name,'seed':seed,'recipe':recipe})
    print(f'heldout generation {i+1}/66 seed={seed} recipe={recipe}',flush=True)
(CORE/'out/heldout_scenes/index.json').write_text(json.dumps(rows,indent=2)+'\n')
