#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Build a private test executable. No installation, host policy or stock binary changes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base="$here/out"
mkdir -p "$base"
cd "$base"
test "$(uname -sm)" = 'Darwin arm64' || { echo 'Requires Apple Silicon and macOS.' >&2; exit 1; }
for program in uv curl tar codesign clang python3; do command -v "$program" >/dev/null; done
for package in glib libslirp pixman; do
  test -d "/opt/homebrew/opt/$package" || { echo "Missing Homebrew $package" >&2; exit 1; }
done
archive=qemu-11.1.3-hvf-src.tar.xz
if ! test -s "$archive"; then
  curl --fail --location --retry 2 --silent --show-error --connect-timeout 12 --max-time 420 \
       "https://github.com/zzunkie/qnx-hvf/releases/download/qemu-11.1.3-hvf/$archive" -o "$archive.part"
  mv "$archive.part" "$archive"
fi
echo "6ff5a81465f396582be21739f13b680c2a806c89669b82fb16002a2387fb4362  $archive" | shasum -a 256 -c -
work=$(mktemp -d "$base/session.XXXXXX")
trap 'rm -rf "$work"' EXIT
tar -C "$work" -xf "$base/$archive"
src="$work/qemu-11.1.3"
python3 "$here/insert.py" "$src"
export UV_CACHE_DIR="$base/cache"
uv venv --python 3.12 "$work/tools"
export PATH="$work/tools/bin:/opt/homebrew/bin:$PATH"
export PKG_CONFIG_PATH="/opt/homebrew/lib/pkgconfig:/opt/homebrew/share/pkgconfig:/opt/homebrew/opt/libffi/lib/pkgconfig"
uv pip install --python "$work/tools/bin/python" ninja==1.13.2 pkgconf==3.0.7.post0 packaging==26.4 \
    pip==26.3.1 wheel==0.48.0 setuptools==84.2.1 "$src"/python/wheels/*.whl
mkdir -p "$src/build"
cd "$src/build"
../configure --python="$work/tools/bin/python" --prefix="$work/runtime" --target-list=aarch64-softmmu \
 --disable-docs --disable-gtk --disable-sdl --disable-cocoa --disable-vnc --disable-debug-info \
 --disable-tools --disable-guest-agent --disable-pvg --enable-slirp --enable-hvf --disable-tcg \
 --disable-capstone --disable-gnutls --disable-png --disable-zstd --disable-libusb --disable-download \
 --disable-libssh --disable-curl --disable-curses --disable-auth-pam --disable-bzip2 \
 --disable-gcrypt --disable-nettle --enable-fdt=internal
nice -n 18 ninja -j 2 qemu-system-aarch64
codesign --verify ./qemu-system-aarch64
codesign --display --entitlements - --xml ./qemu-system-aarch64 2>/dev/null | "$work/tools/bin/python" -c '
import sys,plistlib
if plistlib.loads(sys.stdin.buffer.read())["com.apple.security.hypervisor"] is not True: raise SystemExit(1)'
./qemu-system-aarch64 --version
cp ./qemu-system-aarch64 "$base/qemu-system-aarch64.new"
mv "$base/qemu-system-aarch64.new" "$base/qemu-system-aarch64"
cd "$here"
shasum -a 256 build.sh insert.py earshot-policy.h out/qemu-system-aarch64 >out/receipt.sha256
shasum -a 256 -c out/receipt.sha256
