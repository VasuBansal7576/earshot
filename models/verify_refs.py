#!/usr/bin/env python3
"""Verify all portable golden files and exported model identities before deployment."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parent
for model in ('big','small'):
 d=root/'ref_vectors'/f'{model}-last';m=json.loads((d/'manifest.json').read_text())
 for r in m['files'].values():
  p=d/r['file'];assert p.stat().st_size==r['bytes'],p
  assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256'],p
 for p,sha in [(root/m['onnx'],m['onnx_sha256']),(root/'downloads'/model/'checkpoints/last.pt',m['checkpoint_sha256'])]:
  assert hashlib.sha256(p.read_bytes()).hexdigest()==sha,p
 print(model, 'all reference sizes/SHA256 and ONNX/checkpoint identities verified')
