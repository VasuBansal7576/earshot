"""Non-alarm development material, never the held-out tree.
Builds additional background-only clips from ORIGINAL eval scene stems by
omitting annotated danger sources; no held-out ID/audio/label is consulted.
"""
from pathlib import Path
import hashlib,json
import numpy as np
import soundfile as sf
ROOT=Path(__file__).resolve().parents[2];out=ROOT/'core/out/safety90/dev_backgrounds';out.mkdir(parents=True,exist_ok=True)
danger=lambda s:any(tag in json.dumps(s).lower() for tag in ['siren','alarm','danger_','car_horn'])
index=[]
paths=sorted((ROOT/'world/out/eval').glob('*/scene.json'))
paths += [ROOT/'world/out'/name/'scene.json' for name in ['cafe','street','kitchen','park','home_alone','talk_with_friend']]
for meta in paths:
 j=json.loads(meta.read_text());kept=[s for s in j['sources'] if not danger(s)];removed=[s for s in j['sources'] if danger(s)]
 if not kept:continue
 name=j['scene_id'];dest=out/name;dest.mkdir(exist_ok=True)
 if not (dest/'scene.json').exists():
  if not removed:x,sr=sf.read(meta.parent/'mix_binaural.wav',dtype='float32',always_2d=True)
  else:
   tracks=[]
   for s in kept:
    a,sr=sf.read(meta.parent/s['stem_file'],dtype='float32',always_2d=True);assert sr==16000;tracks.append(a)
   x=np.sum(tracks,axis=0,dtype=np.float64).astype(np.float32)
  assert sr==16000 and x.shape[1]==2
  sf.write(dest/'mix_binaural.wav',x,16000,subtype='FLOAT')
  result={**j,'sources':kept,'removed_danger_source_ids':[s['id'] for s in removed],'source_scene_metadata':str(meta.relative_to(ROOT)),'source_metadata_sha256':hashlib.sha256(meta.read_bytes()).hexdigest(),'purpose':'development background-only false-alert evaluation; no held-out content'}
  (dest/'scene.json').write_text(json.dumps(result,indent=2)+'\n')
 index.append({'scene':name,'removed':[s['id'] for s in removed]})
(out/'index.json').write_text(json.dumps(index,indent=2)+'\n');print(f'development non-alarm pool: {len(index)} original development scenes, danger stems omitted')
