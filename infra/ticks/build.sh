#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Reuse the pinned toolchain and its archive check. No installed binary changes.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out
test ! -L out
echo '534e371d41c93d3fd6321eaad81f1f25794c12e97f615474b594350a24501cb1  ../hvf/build.sh' | shasum -a 256 -c -
work=$(mktemp -d "$PWD/out/observer-build.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/out"
if [[ -f ../hvf/out/qemu-11.1.3-hvf-src.tar.xz ]]; then
    cp ../hvf/out/qemu-11.1.3-hvf-src.tar.xz "$work/out/"
fi
sed 's/earshot-policy\.h/observer.h/' ../hvf/build.sh >"$work/build.sh"
cp insert.py observer.h "$work/"
bash "$work/build.sh"
test ! -e out/qemu-system-aarch64.new
mv "$work/out/qemu-system-aarch64" out/qemu-system-aarch64.new
mv out/qemu-system-aarch64.new out/qemu-system-aarch64
shasum -a 256 build.sh insert.py observer.h ../hvf/build.sh out/qemu-system-aarch64 >out/receipt.sha256.new
mv out/receipt.sha256.new out/receipt.sha256
shasum -a 256 -c out/receipt.sha256
