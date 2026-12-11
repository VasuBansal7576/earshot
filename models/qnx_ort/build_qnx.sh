#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
docker --context colima-earshot run --rm --platform linux/amd64 \
 -v /Users/vasu/qnx800:/root/qnx800:ro \
 -v "$PWD/qnx_ort/license-private:/root/.qnx" \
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
qcc -Vgcc_ntoaarch64le -O3 -std=c11 -Wall -Wextra qnx_ort/adapter_test.c \
 -o qnx_ort/adapter_test.qnx -Lqnx_ort -l:libai_engine_ort.so \
 -Lqnx_ort/bundle/lib -Wl,-rpath-link,/work/qnx_ort/bundle/lib -l:libonnxruntime.so.1.24.4 -lm
' 
