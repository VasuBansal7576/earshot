#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$HOME/qnx800"
exec colima start earshot --vm-type vz --arch aarch64 --vz-rosetta \
  --cpu 4 --memory 6 --disk 35 --mount-type virtiofs \
  --mount "$HOME/qnx800:w" --mount "$root:w" --activate=false
