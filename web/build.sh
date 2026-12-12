#!/bin/bash
# Build the portable DSP illustration with a toolchain outside the project.
set -euo pipefail
cd "$(dirname "$0")/.."
zig="${ZIG:-zig}"
test "$("$zig" version)" = 0.14.1 || { echo 'Use Zig 0.14.1' >&2; exit 1; }
mkdir -p core/out
"$zig" cc -target wasm32-wasi -std=c11 -O3 -mexec-model=reactor -ffp-contract=off \
  -Wall -Wextra -Werror -Wl,--strip-all web/core.c qnx/src/extended_adapter.c \
  core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/earshot.wasm
node - <<'JS'
const fs = require('node:fs');
const bytes = fs.readFileSync('core/out/earshot.wasm');
const moduleWasm = new WebAssembly.Module(bytes);
const imports = WebAssembly.Module.imports(moduleWasm);
if (imports.length) throw new Error('Unexpected dependencies '+JSON.stringify(imports));
const {exports:w} = new WebAssembly.Instance(moduleWasm);
w._initialize?.();
w.reset_engine(0,-60,-60,0);
if (w.process_block(2,0)!==0) throw new Error('Unexpected label for silence');
fs.writeFileSync('site/listen/earshot.wasm',bytes);
console.log(bytes.length+' bytes. Self-contained DSP with zero imports.');
JS
