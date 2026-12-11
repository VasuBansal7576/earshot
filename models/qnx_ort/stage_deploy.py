#!/usr/bin/env python3
"""Stage only explicit public inference artifacts; never private SDK/licence files."""
import tarfile
from pathlib import Path
root=Path(__file__).resolve().parent.parent;q=root/'qnx_ort'
with tarfile.open(q/'deploy.tar','w') as t:
 for p,arc in [(q/'ort_runner.qnx','ort_runner'),(q/'adapter_test.qnx','adapter_test.qnx'),(q/'bundle/lib','lib'),(q/'libai_engine_ort.so','lib/libai_engine_ort.so')]:t.add(p,arcname=arc)
 for model in ('big','small'):
  t.add(root/f'out/{model}-last.onnx',arcname=f'{model}-last.onnx')
  t.add(root/f'ref_vectors/{model}-last',arcname=f'refs/{model}-last')
 if (q/'production').is_dir():t.add(q/'production',arcname='production/models')
print(q/'deploy.tar')
