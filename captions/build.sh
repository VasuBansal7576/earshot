#!/bin/bash
# Optional development-guest extension. The original audio graph is unchanged.
set -euo pipefail
cd "$(dirname "$0")/.."
test -d world/.venv || { echo 'Run make setup first.' >&2; exit 1; }
py=world/.venv/bin/python
"$py" captions/assets.py "${1:---verify}"
source infra/env.sh
docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash /work/captions/compiler.sh
"$py" captions/guest.py --seal
