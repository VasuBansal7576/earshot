#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p direction/out
CFLAGS=(-O3 -std=c11 -ffp-contract=off -Wall -Wextra -Werror)
case "${1:-host}" in
  host)
    clang "${CFLAGS[@]}" direction/{runner,front}.c -lm -o direction/out/front-host
    ;;
  guest)
    source infra/env.sh
    mkdir -p qnx/build/direction
    docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
      -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
      source /root/qnx800/qnxsdp-env.sh >/dev/null
      qcc -Vgcc_ntoaarch64le -D_QNX_SOURCE "$@" direction/runner.c direction/front.c -lm -lsecpol -o qnx/build/direction/earshot-front
    ' bash "${CFLAGS[@]}"
    world/.venv/bin/python direction/guest.py --seal
    ;;
  browser)
    zig="${ZIG:-zig}"
    test "$("$zig" version)" = 0.14.1
    "$zig" cc -target wasm32-wasi "${CFLAGS[@]}" -msimd128 -mexec-model=reactor \
        -Wl,--strip-all -Wl,-z,stack-size=131072 direction/{front,wasm}.c -o direction/out/front.wasm
    node - <<'JS'
const fs=require('node:fs');
const bytes=fs.readFileSync('direction/out/front.wasm'), m=new WebAssembly.Module(bytes);
if(WebAssembly.Module.imports(m).length)throw Error('Expected a standalone module.');
const w=new WebAssembly.Instance(m).exports;
w._initialize?.();
w.clear_front();
if(w.run_front()||w.strength()!==0)throw Error('Unexpected filter response for silence.');
fs.writeFileSync('site/listen/front.wasm',bytes);
console.log(bytes.length+' bytes, zero imports.');
JS
    ;;
  *) echo 'Expected host, guest or browser.' >&2; exit 1;;
esac
