#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
src=models/c_infer
out=qnx/build/native
mkdir -p "$out"
flags=(-O3 -std=c11 -ffp-contract=off -Wall -Wextra)
case "${1:-host}" in
  host)
    for k in original native; do
      extra=()
      if [[ "$k" = native ]]; then extra+=(-DEAR_FAST_NEON); fi
      clang "${flags[@]}" -Werror "${extra[@]}" "$src/earshot.c" "$src/accelerate/capture.c" -o "$out/$k" -lm
    done
    ;;
  guest)
    source infra/env.sh
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      src=models/c_infer
      base=qnx/build/real-real-ort
      out=qnx/build/native
      cc=(qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@")
      for k in original native; do
        extra=()
        if test "$k" = native; then extra+=(-DEAR_FAST_NEON); fi
        "${cc[@]}" "${extra[@]}" "$src/earshot.c" "$src/accelerate/capture.c" -o "$out/$k.qnx" -lm
      done
      "${cc[@]}" -DEAR_FAST_NEON -fPIC -shared "$src/earshot.c" "$src/ai_engine.c" -lm -o "$out/libai_neon.so"
      # Build into a separate directory. Leave the verified shipping sources,
      # ORT engine, optional track banks and security probes untouched.
      test "$(grep -c libai_engine_ort.so qnx/src/ai_ort.c)" = 1
      test "$(grep -c onnxruntime qnx/src/common.c)" = 1
      sed "s/libai_engine_ort.so/libai_neon.so/" qnx/src/ai_ort.c > "$out/ai_native.c"
      sed "s/onnxruntime/neon-speech/" qnx/src/common.c > "$out/common_native.c"
      "${cc[@]}" -O2 -Iqnx/include -Imodels -Iqnx/src -c "$out/common_native.c" -o "$out/common.o"
      "${cc[@]}" -O2 -Iqnx/include -c "$out/ai_native.c" -o "$out/native.o"
      "${cc[@]}" "$base/ai.o" "$out/native.o" "$out/common.o" "$base/stubs.o" "$base/core.a" \
        -lm -lsocket -lsecpol -o "$out/earshot-ai"
      "${cc[@]}" "$base/ctl.o" "$out/common.o" "$base/stubs.o" "$base/core.a" \
        -lm -lsocket -lsecpol -o "$out/earshot-ctl"
    ' bash "${flags[@]}"
    ;;
  *) echo "Use host or guest" >&2; exit 2;;
esac
