#!/bin/bash
# Deliberately separate from the two running speech workers.
set -euo pipefail
cd "$(dirname "$0")/../.."
opts=(-O2 -std=c11 -Wall -Wextra -Werror -ffp-contract=off)
src=(world/recordings/probe.c web/core.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c)
out=world/out/recordings
mkdir -p "$out"
case "${1:-guest}" in
    guest)
        source infra/env.sh
        docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
          -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
          source /root/qnx800/qnxsdp-env.sh >/dev/null
          qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@" -lm -lsecpol -o world/out/recordings/probe.qnx
        ' bash "${opts[@]}" -Wno-error=array-parameter "${src[@]}"
        world/.venv/bin/python world/recordings/measure.py seal
        ;;
    host)
        clang "${opts[@]}" "${src[@]}" -lm -o "$out/probe"
        ;;
    *) echo "Expected host or guest." >&2; exit 1;;
esac
