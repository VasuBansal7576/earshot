#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" = --recordings ]; then
    shift
    exec python3 -I -S bridge/gallery.py "$@"
fi
for python in world/.venv/bin/python bridge/.venv/bin/python hearing/.venv/bin/python python3; do
    if "$python" -c 'import aiohttp, numpy, soundfile, scipy' 2>/dev/null; then
        exec "$python" bridge/listening_room.py "$@"
    fi
done
if [ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = --no-open ]; }; then
    echo "Opening the recordings. Live controls require the bridge dependencies in BUILD.md."
    exec python3 -I -S bridge/gallery.py "$@"
fi
echo 'Install bridge/requirements.txt in bridge/.venv as described in BUILD.md.'
exit 1
