#!/bin/bash
set -eu
cd "$(dirname "$0")"
echo 'Use headphones at low volume. This records 12 seconds of microphone input and the QNX return locally.'
echo 'No playback during recording. Press Return to record or Ctrl+C to cancel.'
read -r
capture="bridge/out/room-$(date '+%Y%m%d-%H%M%S')"
world/.venv/bin/python qnx/low_delay.py world/.venv/bin/python bridge/earshot_world.py --mic --seconds 12 --no-play --capture "$capture"
open "$capture"
