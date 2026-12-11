#!/usr/bin/env python3
"""Select fastest measured guest p99 per model, after long audio parity passes."""
import hashlib,json,shutil,tarfile
from pathlib import Path
root=Path(__file__).resolve().parent.parent;q=root/'qnx_ort';dest=q/'production';dest.mkdir(exist_ok=True)
bench=json.loads((q/'logs/guest-bench.json').read_text());drift=json.loads((q/'logs/drift.json').read_text());assert len(drift)==2 and all(x['audio_pass'] for x in drift)
selections=[]
for model in ('big','small'):
 row=min((x for x in bench if x['model']==model),key=lambda x:x['p99_ms']);d=dest/model;d.mkdir(exist_ok=True)
 (d/'ai_engine.conf').write_text(f'model={model}\nthreads={row["threads"]}\n')
 shutil.copyfile(root/f'out/{model}-last.onnx',d/f'{model}-last.onnx')
 selections.append({'model':model,'route':'official QNX ORT1.24.4','threads':row['threads'],'guest_p99_ms':row['p99_ms'],'p99_headroom_target_pass':row['p99_ms']<=3,'audio_drift_test_pass':True,'model_dir':str(d)})
(q/'production/selection.json').write_text(json.dumps(selections,indent=2)+'\n')
with tarfile.open(q/'production.tar','w') as t:
 t.add(dest,arcname='models');t.add(q/'bundle/lib',arcname='lib');t.add(q/'libai_engine_ort.so',arcname='lib/libai_engine_ort.so');t.add(q/'PACKAGES.md',arcname='licences/PACKAGES.md');t.add(q/'downloads/onnxruntime-LICENSE',arcname='licences/ONNXRuntime-LICENSE');t.add(root/'PROVENANCE.md',arcname='licences/PROVENANCE.md')
print(json.dumps(selections,indent=2))
