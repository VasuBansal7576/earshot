#!/usr/bin/env python3
"""Bind two BIG threads and one SMALL thread to reduce cross-lane contention, after long audio parity passes."""
import hashlib,json,shutil,tarfile
from pathlib import Path
root=Path(__file__).resolve().parent.parent;q=root/'qnx_ort';dest=q/'production';dest.mkdir(exist_ok=True)
# Short historical timings are not a new build's acceptance evidence.
drift_path=q/'logs/drift.json'
if drift_path.is_file():
 drift=json.loads(drift_path.read_text())
 assert len(drift)==2 and all(x['audio_pass'] for x in drift)
(dest/'big').mkdir(exist_ok=True)
for name in ['big5','mlp5']:
 shutil.copyfile(root/f'out/{name}-last.onnx',dest/f'big/{name}-last.onnx')
selections=[]
for model in ('big','small'):
 d=dest/model;d.mkdir(exist_ok=True)
 threads=2 if model=='big' else 1
 (d/'ai_engine.conf').write_text(f'model={model}\nthreads={threads}\n')
 shutil.copyfile(root/f'out/{model}-last.onnx',d/f'{model}-last.onnx')
 selections.append({'model':model,'route':'official QNX ORT1.24.4','threads':threads,
    'model_dir':f'models/{model}','sha256':hashlib.sha256((d/f'{model}-last.onnx').read_bytes()).hexdigest()})
for model in ('mlp5','big5'):
 selections.append({'model':model,'route':'live' if model=='mlp5' else 'studio','threads_per_bank':1,
    'model_dir':'models/big','sha256':hashlib.sha256((dest/f'big/{model}-last.onnx').read_bytes()).hexdigest()})
(q/'production/selection.json').write_text(json.dumps(selections,indent=2)+'\n')
with tarfile.open(q/'production.tar','w') as t:
 t.add(q/'libtracks.so',arcname='lib/libtracks.so')
 t.add(q/'liblive.so',arcname='lib/liblive.so')
 t.add(dest/'big/mlp5-last.onnx',arcname='models/big/mlp5-last.onnx')
 for model in ('big','small'):
  for file in ('ai_engine.conf',f'{model}-last.onnx'):
   t.add(dest/model/file,arcname=f'models/{model}/{file}')
 t.add(dest/'big/big5-last.onnx',arcname='models/big/big5-last.onnx')
 t.add(q/'bundle/lib',arcname='lib');t.add(q/'libai_engine_ort.so',arcname='lib/libai_engine_ort.so');t.add(q/'PACKAGES.md',arcname='licences/PACKAGES.md');t.add(q/'downloads/onnxruntime-LICENSE',arcname='licences/ONNXRuntime-LICENSE');t.add(root/'PROVENANCE.md',arcname='licences/PROVENANCE.md')
print(json.dumps(selections,indent=2))
