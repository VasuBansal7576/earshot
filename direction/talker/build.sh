#!/bin/bash
# Build only the optional, one-request helper. No change to the deployed audio graph.
set -euo pipefail
cd "$(dirname "$0")/../.."
cflags=(-O3 -std=c11 -ffp-contract=off -Wall -Wextra -Werror)
include=models/qnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime
test -s "$include/onnxruntime_c_api.h" || { echo 'Prepare the QNX ONNX Runtime package first.'; exit 1; }
src=direction/talker
case "${1:-host}" in
  host)
    d=direction/out/talker
    mkdir -p "$d"
    lib=$(models/.venv/bin/python -c 'import pathlib,sysconfig
root=pathlib.Path(sysconfig.get_paths()["purelib"])/"onnxruntime/capi"
libs=list(root.glob("libonnxruntime.*.dylib"))
assert len(libs)==1
print(libs[0])')
    ln -sfn "$lib" "$d/libonnxruntime.1.dylib"
    for name in main probe; do
      clang "${cflags[@]}" -I"$include" "$src"/{features,speaker}.c direction/front.c "$src/$name.c" \
        "$lib" -Wl,-rpath,"$PWD/$d" -lm -o "$d/$name"
    done
    ;;
  guest)
    source infra/env.sh
    mkdir -p qnx/build/talker
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@" direction/talker/{features,speaker,main}.c direction/front.c \
        -Lmodels/qnx_ort/bundle/lib -Wl,-rpath-link,/work/models/qnx_ort/bundle/lib \
        -l:libonnxruntime.so.1.24.4 -lm -lsecpol -o qnx/build/talker/earshot-follow
    ' bash "${cflags[@]}" -I"$include"
    world/.venv/bin/python direction/talker/guest_voice.py --seal
    ;;
  *) echo 'Expected host or guest.' >&2; exit 2;;
esac
