#!/usr/bin/env bash
# Run from models/ with the original pinned upstream checkout already present.
set -euo pipefail
export UV_CACHE_DIR="$PWD/.uv-cache"
export MPLCONFIGDIR="$PWD/.mpl-cache"
export NUMBA_CACHE_DIR="$PWD/.numba-cache"
export XDG_CACHE_HOME="$PWD/.xdg-cache"
mkdir -p logs out/quality out/demo downloads/quality
~/.local/bin/uv pip install --python .venv/bin/python -r requirements-quality.lock.txt
.venv/bin/python fetch_quality.py --downloads-only
.venv/bin/python -c "import tarfile; tarfile.open('downloads/quality/mini.tar.gz').extractall('downloads/quality', filter='data')"
.venv/bin/python build_quality_set.py > logs/quality-set.log 2>&1
.venv/bin/python build_quality_set.py --count 8 --split val --start-seed 9000 --tag calibration > logs/quality-calibration.log 2>&1
.venv/bin/python fetch_quality.py
.venv/bin/python quality_eval.py > logs/quality-eval.log 2>&1
.venv/bin/python tune_agc.py > logs/agc-tuning.log 2>&1
.venv/bin/python - <<'PY'
import json,subprocess
from pathlib import Path
r=json.loads(Path('out/quality/agc-tuning.json').read_text())
with open('logs/quality-eval-tuned.log','w') as f:
 subprocess.run(['.venv/bin/python','quality_eval.py','--tag','tuned','--policies','agc_tuned','--target-rms',str(r['selected_target_rms'])],stdout=f,stderr=subprocess.STDOUT,check=True)
PY
.venv/bin/python verify_agc.py
.venv/bin/python - <<'PY'
import json,subprocess
from pathlib import Path
s=json.loads(Path('out/quality/summary.json').read_text())+json.loads(Path('out/quality/summary-tuned.json').read_text());best=max((r for r in s if r['class']=='speech' and r['policy'] in ['agc','agc_tuned']),key=lambda r:r['si_snr_i_mean']); policy='agc-policy.json' if best['policy']=='agc' else 'agc-policy-tuned.json'; target=json.loads(Path('out/quality',policy).read_text())['target_rms']
subprocess.run(['.venv/bin/python','verify_agc.py','--target-rms',str(target)],check=True)
with open('logs/quality-demo-final.log','w') as f:
 subprocess.run(['.venv/bin/python','demo_quality.py','--model',best['model'],'--checkpoint',best['checkpoint'],'--target-rms',str(target)],stdout=f,stderr=subprocess.STDOUT,check=True)
PY
.venv/bin/python inspect_quality_failure.py
.venv/bin/python quality_report.py
