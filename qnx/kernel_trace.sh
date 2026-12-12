#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source infra/env.sh
name=${1:-field-timing}
[[ $name = field-timing || $name = field-kill || $name = field-word ]] || exit 2
docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" -v "$PWD/bridge/out/$name:/out" "$QNX_HVF_IMAGE" bash -ec '
 source /root/qnx800/qnxsdp-env.sh >/dev/null
 traceprinter -f /out/scheduler.kev > /out/scheduler.txt'
python3 qnx/kernel_trace.py "$name"
