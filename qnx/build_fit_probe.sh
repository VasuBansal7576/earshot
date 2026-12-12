#!/bin/bash
# Verify the fit member that was linked into the deployed output owner.
set -euo pipefail
cd "$(dirname "$0")/.."
source infra/env.sh
docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
    -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
    source /root/qnx800/qnxsdp-env.sh >/dev/null
    d=qnx/build/real-real-ort
    ntoaarch64-ar p "$d/core.a" core-fit.o | cmp "$d/core-fit.o" -
    qcc -Vgcc_ntoaarch64le -std=c11 -D_QNX_SOURCE -O2 -Wall -Wextra -Werror \
        tests/fit_object.c "$d/core-fit.o" -lm -o qnx/build/fit-probe'
