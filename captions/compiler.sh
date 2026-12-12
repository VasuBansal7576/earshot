#!/bin/bash
set -euo pipefail
source /root/qnx800/qnxsdp-env.sh >/dev/null
cd /work/out/captions/vendor
out=/work/out/captions/obj
mkdir -p "$out"
sed -e 's/@GGML_VERSION@/1.0.0/g' -e 's/@GGML_BUILD_COMMIT@/96ec4d9823/g' ggml/src/ggml-version.h.in >"$out/ggml-version.h"
printf '#define WHISPER_VERSION "1.9.6"\n' >"$out/whisper-version.h"
common=(-Vgcc_ntoaarch64le -D_QNX_SOURCE -DGGML_USE_CPU -DNDEBUG -O2 -march=armv8-a+simd
    -Iinclude -Isrc -Iggml/include -Iggml/src -Iggml/src/ggml-cpu -I"$out")
files=(ggml/src/{ggml.c,ggml.cpp,ggml-alloc.c,ggml-backend.cpp,ggml-backend-meta.cpp,ggml-opt.cpp,ggml-threading.cpp,ggml-quants.c,gguf.cpp,ggml-backend-dl.cpp,ggml-backend-reg.cpp}
       ggml/src/ggml-cpu/{ggml-cpu.c,ggml-cpu.cpp,repack.cpp,hbm.cpp,quants.c,traits.cpp,amx/amx.cpp,amx/mmq.cpp,tiled/tiled.cpp,tiled/tiled-kernel.cpp,binary-ops.cpp,unary-ops.cpp,vec.cpp,ops.cpp,arch/arm/quants.c,arch/arm/repack.cpp}
       src/{whisper.cpp,aneforge/whisper-aneforge.cpp})
objects=()
for src in "${files[@]}"; do
    obj="$out/${src//\//_}.o"
    objects+=("$obj")
    echo "$src"
    case "$src" in
        *.c) qcc "${common[@]}" -std=gnu11 -c "$src" -o "$obj";;
        *) q++ "${common[@]}" -std=gnu++17 -include "$out/whisper-version.h" -c "$src" -o "$obj";;
    esac
done
echo "Link the QNX word helper"
q++ "${common[@]}" -std=gnu++17 -Wall -Wextra -Werror -c /work/captions/words.cpp -o "$out/words.o"
q++ -Vgcc_ntoaarch64le -Wl,--gc-sections -o /work/out/captions/earshot-words "${objects[@]}" "$out/words.o" -lm -lsecpol
ntoaarch64-readelf -d /work/out/captions/earshot-words | grep NEEDED
