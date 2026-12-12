#!/bin/sh
set -eu
cd "$(dirname "$0")"
for python in world/.venv/bin/python bridge/.venv/bin/python hearing/.venv/bin/python python3; do
    if "$python" -c 'import aiohttp, numpy, soundfile, scipy' 2>/dev/null; then
        exec "$python" bridge/listening_room.py "$@"
    fi
done
echo 'Install bridge/requirements.txt in bridge/.venv as described in BUILD.md.'
exit 1
