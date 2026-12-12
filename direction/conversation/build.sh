#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
flags=(-O3 -std=c11 -ffp-contract=off -Wall -Wextra -Werror)
src=direction/conversation
case "${1:-guest}" in
  guest)
    source infra/env.sh
    mkdir -p qnx/build/direction
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE -Iqnx/include "$@" direction/conversation/main.c \
        direction/front.c qnx/src/ai_ort.c -lm -lsecpol -o qnx/build/direction/earshot-conversation
    ' bash "${flags[@]}"
    world/.venv/bin/python "$src/guest_pair.py" --seal
    ;;
  host)
    dir=direction/out/conversation
    mkdir -p "$dir"
    include=models/qnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime
    lib=$(models/.venv/bin/python -c 'import pathlib,sysconfig
root=pathlib.Path(sysconfig.get_paths()["purelib"])/"onnxruntime/capi"
libs=list(root.glob("libonnxruntime.*.dylib"))
assert len(libs)==1
print(libs[0])')
    ln -sfn "$lib" "$dir/libonnxruntime.1.dylib"
    clang "${flags[@]}" -I"$include" "$src/main.c" direction/front.c models/qnx_ort/ort_engine.c \
      "$lib" -Wl,-rpath,"$PWD/$dir" -lm -o "$dir/reference"
    ;;
  *) echo 'Expected host or guest.' >&2; exit 2;;
esac
