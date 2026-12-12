#!/bin/bash
set -eu
cd "$(dirname "$0")"
for python in world/.venv/bin/python bridge/.venv/bin/python hearing/.venv/bin/python python3; do
    if "$python" -c 'import aiohttp, qrcode' 2>/dev/null; then
        exec "$python" bridge/phone.py "$@"
    fi
done
echo 'Install bridge/requirements.txt as described in BUILD.md.'
exit 1
