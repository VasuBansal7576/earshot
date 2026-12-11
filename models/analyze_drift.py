#!/usr/bin/env python3
"""Compare continuous QNX outputs to continuous PyTorch, with windowed drift evidence."""
import json,hashlib
import numpy as np
from pathlib import Path
root=Path(__file__).resolve().parent;rows=[]
for name in ('big','small'):
 d=root/'ref_vectors'/f'{name}-last-long';ref=np.fromfile(d/'neural_output.f32',dtype='<f4').reshape(10000,96).astype('float64');out=np.fromfile(d/'qnx-ort-output.f32',dtype='<f4').reshape(10000,96).astype('float64')
 windows=[]
 for label,start in [('first',0),('middle',4500),('last',9000)]:
  a=ref[start:start+1000];b=out[start:start+1000];e=a-b;windows.append({'window':label,'start_block':start,'blocks':1000,'max_abs':float(np.max(np.abs(e))),'snr_db':float(10*np.log10(np.sum(a*a)/max(np.sum(e*e),1e-30))),'rmse':float(np.sqrt(np.mean(e*e)))})
 a=np.fromfile(d/'final_state.f32',dtype='<f4');b=np.fromfile(d/'qnx-ort-output.f32.state',dtype='<f4');assert a.shape==b.shape
 paths=[d/'neural_output.f32',d/'qnx-ort-output.f32',d/'final_state.f32',d/'qnx-ort-output.f32.state']
 r={'model':name,'blocks':10000,'reset_count':1,'max_abs':float(np.max(np.abs(ref-out))),'snr_db':float(10*np.log10(np.sum(ref*ref)/max(np.sum((ref-out)**2),1e-30))),'final_state_max_abs':float(np.max(np.abs(a-b))),'windows':windows,'audio_pass':bool(np.max(np.abs(ref-out))<=1e-4 and min(w['snr_db'] for w in windows)>=60),'files':{str(p.relative_to(root)):{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths}}
 rows.append(r);print(json.dumps(r),flush=True)
(root/'qnx_ort/logs/drift.json').write_text(json.dumps(rows,indent=2)+'\n')
if not all(r['audio_pass'] for r in rows):raise SystemExit(1)
