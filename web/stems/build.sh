#!/bin/bash
# A numeric runner for four passes over a local file. No trained parameters.
set -euo pipefail
cd "$(dirname "$0")/../.."
zig="${ZIG:-zig}"
test "$("$zig" version)" = 0.14.1 || { echo 'Use Zig 0.14.1' >&2; exit 1; }
mkdir -p core/out
"$zig" cc -target wasm32-wasi -std=c11 -O3 -mexec-model=reactor -ffp-contract=off \
  -msimd128 -DEAR_TILED_BROWSER -Wall -Wextra -Werror -Wl,--strip-all -Wl,-z,stack-size=131072 \
  web/stems/bank.c -o core/out/bank.wasm
node - <<'JS'
const fs=require('node:fs'),assert=require('node:assert/strict');
const bytes=fs.readFileSync('core/out/bank.wasm'),mod=new WebAssembly.Module(bytes);
assert.deepEqual(WebAssembly.Module.imports(mod),[]);
const {exports:w}=new WebAssembly.Instance(mod);
w._initialize?.();
assert(w.load_bank(42)<0 && w.load_bank(4480008)<0 && w.select_group(1)<0 && w.step_bank()<0);
assert(w.label_at(0,4)===17 && w.label_at(0,5)<0 && w.label_at(4,0)<0);
fs.writeFileSync('site/listen/bank.wasm',bytes);
console.log(bytes.length+' bytes. No WASM imports. Memory '+w.memory.buffer.byteLength);
JS
