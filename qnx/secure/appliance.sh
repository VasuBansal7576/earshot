#!/bin/bash
# Separate bootable evaluation image. Never rewrite a mounted development disk.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
source "$root/infra/env.sh"
cd "$root"
profile="$root/infra/vm/a64-appliance"
if [[ -e "$profile" || -e docs/evidence/field/build.json ]]; then
    echo "Preserved the existing appliance or measurements. Use make qualify in the repository root." >&2
    exit 1
fi
if ps -axo command= | grep '[q]emu-system-aarch64' | grep -Fq "$profile/output/disk-qemu"; then
    echo "Appliance is running" >&2; exit 1
fi
mkdir -p "$profile/local/snippets"
cp infra/vm/a64/local/options "$profile/local/options"
cp -R infra/vm/a64/local/misc_files "$profile/local/"
cp infra/state/ssh/guest.pub "$profile/local/ssh_ident.pub"
cp infra/vm/a64-secure/local/snippets/{options,ifs_files,startup_postfs}.earshot "$profile/local/snippets/"
sed -i '' 's|/work/qnx/secure/secpol.bin|/work/infra/vm/a64-appliance/secpol.bin|' "$profile/local/snippets/ifs_files.earshot"
{
  for f in qnx/build/real-real-ort/earshot-* qnx/{start,stop}.sh; do
    echo "[uid=0 gid=0 perms=755] earshot/${f##*/}=/work/$f"
  done
  for f in usr/sbin/plms usr/sbin/plmsctrl usr/lib/libplms.so.1; do
    echo "[uid=0 gid=0 perms=755] earshot/plms/$f=/root/qnx800/target/qnx/aarch64le/$f"
  done
  echo "[uid=0 gid=0 perms=644] earshot/workers.plms=/work/qnx/workers.plms"
  echo "[uid=0 gid=0 perms=644] earshot/index.html=/work/phone/index.html"
  echo "[uid=0 gid=0 perms=644] earshot/production.tar=/work/models/qnx_ort/production.tar"
  echo "[uid=0 gid=0 perms=644] earshot/runtime.conf=/work/qnx/build/real-real-ort/runtime.conf"
} > "$profile/local/snippets/data_files.earshot"
cat > "$profile/local/snippets/post_start.earshot" <<'GUEST'
(cd /data/earshot && { test -f lib/libtracks.so || tar -xf production.tar; } && ./start.sh) > /data/earshot/autostart.log 2>&1 &
GUEST
docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" -v "$root:/work" -w /work/infra/vm/a64-appliance "$QNX_HVF_IMAGE" bash -ec '
 source /root/qnx800/qnxsdp-env.sh >/dev/null
 secpolcompile -o secpol.bin /work/qnx/secure/earshot.policy
 mkqnximage --clean --force --noprompt --arch=aarch64le --type=qemu --part-sizes=full --data-size=512 --ssh-ident=/work/infra/state/ssh/guest.pub --secpol=no --policy=none --slm=no
'
shasum -a 256 "$profile/output/ifs.bin" > "$profile/.earshot-ready"
