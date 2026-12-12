#!/bin/bash
# Build both variants in the disposable host directory. Leave the app alone.
set -euo pipefail
cd "$(dirname "$0")/../.."
zig="${ZIG:-zig}"
test "$("$zig" version)" = 0.14.1 || { echo 'Use Zig 0.14.1' >&2; exit 1; }
mkdir -p core/out/voice-speed
args=(cc -target wasm32-wasi -std=c11 -O3 -mexec-model=reactor -ffp-contract=off
  -msimd128 -Wall -Wextra -Werror -Wl,--strip-all -Wl,-z,stack-size=131072)
"$zig" "${args[@]}" web/voice.c models/c_infer/earshot.c -o core/out/voice-speed/A.wasm
"$zig" "${args[@]}" -DEAR_TILED_BROWSER web/voice.c web/voice_speed/packed.c -o core/out/voice-speed/B.wasm
node - <<'JS'
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
for(const key of ['A','B']){
  const bytes=fs.readFileSync('core/out/voice-speed/'+key+'.wasm');
  const digest=crypto.createHash('sha256').update(bytes).digest('hex');
  if(key==='A')assert.equal(digest,'a152294262247077c51042cd013d32f5715e2d91b8852f29896e97275e7c11f1');
  const mod=new WebAssembly.Module(bytes);
  assert.deepEqual(WebAssembly.Module.imports(mod),[]);
  const {exports:w}=new WebAssembly.Instance(mod);
  w._initialize?.();
  assert(w.load_voice(4)<0&&w.estimate(0)<0);
  console.log(key,bytes.length,w.memory.buffer.byteLength,digest);
}
JS
