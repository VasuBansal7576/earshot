#!/bin/bash
# The model itself stays with its publisher. This builds the C11 runner only.
set -euo pipefail
cd "$(dirname "$0")/.."
zig="${ZIG:-zig}"
test "$("$zig" version)" = 0.14.1 || { echo 'Use Zig 0.14.1' >&2; exit 1; }
mkdir -p core/out
"$zig" cc -target wasm32-wasi -std=c11 -O3 -mexec-model=reactor -ffp-contract=off \
  -msimd128 -Wall -Wextra -Werror -Wl,--strip-all -Wl,-z,stack-size=131072 \
  web/voice.c models/c_infer/earshot.c -o core/out/voice.wasm
node - <<'JS'
const fs = require('node:fs');
const bytes = fs.readFileSync('core/out/voice.wasm');
const moduleWasm = new WebAssembly.Module(bytes);
const imports = WebAssembly.Module.imports(moduleWasm);
if (imports.length) throw new Error('Unexpected dependencies '+JSON.stringify(imports));
const {exports:w} = new WebAssembly.Instance(moduleWasm);
w._initialize?.();
if(w.load_voice(4)>=0||w.estimate(0)>=0)throw new Error('Malformed input accepted');
fs.writeFileSync('site/listen/voice.wasm',bytes);
console.log(bytes.length+' bytes. No WASM imports.');
JS
