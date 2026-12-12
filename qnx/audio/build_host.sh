#!/bin/bash
# Apple's clang plus GLib. No bus daemon or Homebrew service required.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p qnx/build/sound
if command -v pkg-config >/dev/null && pkg-config --exists gio-unix-2.0; then
    read -ra flags <<<"$(pkg-config --cflags --libs gio-unix-2.0)"
else
    base="${GLIB_PREFIX:-/opt/homebrew/opt/glib}"
    test -r "$base/include/glib-2.0/gio/gio.h" || { echo 'Set GLIB_PREFIX to the GLib installation'; exit 1; }
    flags=(-I"$base/include/glib-2.0" -I"$base/include/gio-unix-2.0" -I"$base/lib/glib-2.0/include"
           -L"$base/lib" -lgio-2.0 -lgobject-2.0 -lglib-2.0)
fi
clang -O2 -std=c11 -Wall -Wextra -Werror qnx/audio/host_audio.c "${flags[@]}" -o qnx/build/sound/host-audio
