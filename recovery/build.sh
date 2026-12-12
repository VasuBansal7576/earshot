#!/bin/bash
# Build only private copies. Never install on the development guest.
set -euo pipefail
cd "$(dirname "$0")/.."
out=qnx/build/recovery
mkdir -p "$out"
flags=(-std=c11 -O3 -Wall -Wextra -ffp-contract=off -Iqnx/include -Imodels -Irecovery)
case "${1:-controls}" in
  controls|model)
    clang "${flags[@]}" -Werror recovery/control.c -lm -o "$out/controls"
    "$out/controls"
    if [ "${1:-controls}" = model ]; then
      clang "${flags[@]}" -Werror -DREAL -DEAR_FAST_NEON recovery/control.c \
        models/c_infer/earshot.c recovery/engine.c -lm -o "$out/model"
      "$out/model" models/c_infer
    fi
    ;;
  guest)
    python3 recovery/overlay.py
    source infra/env.sh
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      out=qnx/build/recovery
      base=qnx/build/real-real-ort
      cc=(qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@")
      "${cc[@]}" -DEAR_FAST_NEON -fPIC -shared models/c_infer/earshot.c recovery/engine.c -lm -o "$out/libai_context.so"
      # The allocator needs the AGC layout but neither static processing function.
      "${cc[@]}" -O2 -Iqnx/src -Wno-unused-function -Werror -c "$out/common.c" -o "$out/common.o"
      for src in worker dynamic; do
        "${cc[@]}" -O2 -Iqnx/src -Werror -c "$out/$src.c" -o "$out/$src.o"
      done
      common=("$out/common.o" "$base/stubs.o" "$base/core.a" -lm -lsocket -lsecpol)
      "${cc[@]}" "$out/worker.o" "$out/dynamic.o" "${common[@]}" -o "$out/earshot-ai-big"
      "${cc[@]}" "$base/supervisor.o" "${common[@]}" -o "$out/earshot-supervisor"
    ' bash "${flags[@]}"
    ;;
  *) echo "Use controls, model or guest" >&2; exit 2;;
esac
