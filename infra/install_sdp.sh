#!/bin/bash
# Optional licensed installation. Reads a private options file on stdin in the container.
# Usage: infra/install_sdp.sh /absolute/path/to/private-qnx-options
set +x
set -euo pipefail
umask 077
infra=$(cd "$(dirname "$0")" && pwd)
source "$infra/env.sh"
if [[ $# != 1 || $1 != /* || ! -f $1 || ! -r $1 ]]; then
  echo 'Usage: infra/install_sdp.sh /absolute/path/to/private-qnx-options' >&2
  exit 2
fi
# Validate without sourcing/evaluating the file or printing any of its contents.
python3 - "$1" <<'PY'
import os, stat, sys
p = sys.argv[1]
s = os.stat(p)
if s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) & 0o077:
    sys.exit('Credentials file must be owned by you with mode 600 or 400.')
lines = open(p, encoding='utf-8').read().splitlines()
if len(lines) != 4 or lines[0] != '-myqnx.user' or lines[2] != '-myqnx.password' or not lines[1] or not lines[3]:
    sys.exit('Expected four lines: -myqnx.user, username, -myqnx.password, password.')
PY
docker image inspect "$QNX_HVF_IMAGE" >/dev/null
mkdir -p "$QNX_SDP" "$QNX_LICENSE" "$infra/state/qsc" "$infra/downloads"
# Input goes directly from the caller's file to an in-memory Linux descriptor.
# No Docker environment variable, command argument or disk copy holds the secret.
exec docker run --rm -i --platform linux/amd64 \
  --mount "type=bind,src=$QNX_SDP,dst=/root/qnx800" \
  --mount "type=bind,src=$QNX_LICENSE,dst=/root/.qnx" \
  --mount "type=bind,src=$infra/..,dst=/work" \
  "$QNX_HVF_IMAGE" python3 /work/infra/install_sdp.py < "$1"
