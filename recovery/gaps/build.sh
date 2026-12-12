#!/bin/bash
# Use the same Arm build products and speech engine as the parent experiment.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=qnx/build/gaps
mkdir -p "$out"
flags=(-std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off -Iqnx/include -Imodels -Imodels/c_infer -Irecovery/gaps)
case "${1:-controls}" in
  controls|model)
    clang "${flags[@]}" -O1 -g -fsanitize=address,undefined recovery/gaps/controls.c -o "$out/control" -lm
    "$out/control"
    if [ "${1:-controls}" = model ]; then
      clang "${flags[@]}" -DREAL -DEAR_FAST_NEON recovery/gaps/controls.c \
        models/c_infer/earshot.c -o "$out/model" -lm
      scratch=$(mktemp -d "$out/model-test-XXXXXXXX")
      trap 'rm -f "$scratch"/*.weights "$scratch/ai_engine.conf"; rmdir "$scratch"' EXIT
      for name in small big; do
        ln -s "$PWD/models/c_infer/$name.weights" "$scratch/$name.weights"
        printf 'model=%s\n' "$name" > "$scratch/ai_engine.conf"
        "$out/model" "$scratch"
      done
    fi
    ;;
  guest)
    python3 recovery/gaps/variant.py
    source infra/env.sh
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      out=qnx/build/gaps
      base=qnx/build/real-real-ort
      native=qnx/build/native
      cc=(qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@")
      for variant in fill test; do
        "${cc[@]}" -Iqnx/src -c "$out/$variant.c" -o "$out/$variant.o"
        "${cc[@]}" "$out/$variant.o" "$native/native.o" "$native/common.o" "$base/stubs.o" "$base/core.a" \
          -lm -lsocket -lsecpol -o "$out/$variant"
      done
    ' bash "${flags[@]}"
    ;;
  *) echo "Use controls, model or guest" >&2; exit 2 ;;
esac
