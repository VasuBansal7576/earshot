#!/bin/bash
# Double-click on the provisioned Mac to open an isolated one-core trial.
set -eu
cd "$(dirname "$0")"
if [[ ! -x world/.venv/bin/python || ! -s qnx/build/native/libai_neon.so ]]; then
    echo "This trial needs a provisioned developer checkout. See Arm trial in BUILD.md."
    exit 1
fi
exec world/.venv/bin/python -u models/c_infer/accelerate/session.py "$@"
