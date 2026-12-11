#!/bin/sh
# Stage our files only. Deliberately never boots or reboots the shared guest.
set -eu
cd "$(dirname "$0")/.."
KEY=/Users/vasu/Desktop/Earshot/infra/state/ssh/guest
KNOWN=/Users/vasu/Desktop/Earshot/infra/state/ssh/known_hosts
ssh -p 2222 -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$KNOWN" root@127.0.0.1 'mkdir -p /tmp/models/ort'
python3 qnx_ort/stage_deploy.py
scp -O -P 2222 -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$KNOWN" qnx_ort/deploy.tar root@127.0.0.1:/tmp/models/ort/
ssh -p 2222 -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$KNOWN" root@127.0.0.1 'cd /tmp/models/ort && tar -xf deploy.tar'
