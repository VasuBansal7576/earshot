#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
license="$PWD/qnx_ort/license-private"
if [ ! -d "$license" ]; then license="$PWD/../infra/state/license"; fi
test -d "$license" || { echo "Provision the QNX host licence as described in BUILD.md"; exit 1; }
docker --context colima-earshot run --rm --platform linux/amd64 \
 -v "$HOME/qnx800:/root/qnx800:ro" \
 -v "$license:/root/.qnx" \
 -v "$PWD:/work" -w /work earshot-qnx-host:22.04 bash -lc '
set -eu
source /root/qnx800/qnxsdp-env.sh >/dev/null
qcc -Vgcc_ntoaarch64le -O3 -ffp-contract=off -std=c11 -Wall -Wextra \
 -Iqnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime \
 -DEARSHOT_ORT_CLI qnx_ort/ort_engine.c -o qnx_ort/ort_runner.qnx \
 -Lqnx_ort/bundle/lib -Wl,-rpath-link,/work/qnx_ort/bundle/lib -l:libonnxruntime.so.1.24.4 -lm
qcc -Vgcc_ntoaarch64le -O3 -ffp-contract=off -std=c11 -fPIC -shared \
 -Iqnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime \
 qnx_ort/ort_engine.c -o qnx_ort/libai_engine_ort.so \
 -Lqnx_ort/bundle/lib -Wl,-rpath-link,/work/qnx_ort/bundle/lib -l:libonnxruntime.so.1.24.4 -lm
qcc -Vgcc_ntoaarch64le -O3 -ffp-contract=off -std=c11 -D_QNX_SOURCE -fPIC -shared \
 -Iqnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime \
 qnx_ort/tracks.c -o qnx_ort/libtracks.so \
 -Lqnx_ort/bundle/lib -Wl,-rpath-link,/work/qnx_ort/bundle/lib -l:libonnxruntime.so.1.24.4 -lm
qcc -Vgcc_ntoaarch64le -O3 -ffp-contract=off -std=c11 -D_QNX_SOURCE -fPIC -shared \
 -Iqnx_ort/packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime \
 -DEARSHOT_LIVE qnx_ort/tracks.c -o qnx_ort/liblive.so \
 -Lqnx_ort/bundle/lib -Wl,-rpath-link,/work/qnx_ort/bundle/lib -l:libonnxruntime.so.1.24.4 -lm
qcc -Vgcc_ntoaarch64le -O3 -std=c11 -Wall -Wextra qnx_ort/adapter_test.c \
 -o qnx_ort/adapter_test.qnx -Lqnx_ort -l:libai_engine_ort.so \
 -Lqnx_ort/bundle/lib -Wl,-rpath-link,/work/qnx_ort/bundle/lib -l:libonnxruntime.so.1.24.4 -lm
' 
