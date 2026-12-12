#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
cflags=(-O3 -std=c11 -ffp-contract=off -Wall -Wextra -Werror)
include=models/qnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime
test -s "$include/onnxruntime_c_api.h" || { echo 'Prepare the QNX ONNX Runtime package first.'; exit 1; }
src=world/recordings/second
d=world/out/recordings/second
mkdir -p "$d"
case "${1:-host}" in
  host)
    lib=$(models/.venv/bin/python -c 'import pathlib,sysconfig
root=pathlib.Path(sysconfig.get_paths()["purelib"])/"onnxruntime/capi"
libs=list(root.glob("libonnxruntime.*.dylib"))
assert len(libs)==1
print(libs[0])')
    ln -sfn "$lib" "$d/libonnxruntime.1.dylib"
    clang "${cflags[@]}" -I"$include" "$src/classify.c" "$lib" -Wl,-rpath,"$PWD/$d" -lm -o "$d/classify"
    ;;
  guest)
    source infra/env.sh
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@" world/recordings/second/classify.c \
        -Lmodels/qnx_ort/bundle/lib -Wl,-rpath-link,/work/models/qnx_ort/bundle/lib \
        -l:libonnxruntime.so.1.24.4 -lm -lsecpol -o world/out/recordings/second/classify.qnx
    ' bash "${cflags[@]}" -I"$include"
    world/.venv/bin/python "$src/run.py" seal
    ;;
  *) echo 'Expected host or guest.' >&2; exit 2;;
esac
