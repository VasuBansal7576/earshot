#!/bin/bash
# Build a separate security test image. Does NOT stop or boot any guest.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
source "$root/infra/env.sh"
profile="$root/infra/vm/a64-secure"
python3 - "$profile" <<'CHECK_RUNNING'
import subprocess,sys
profile=sys.argv[1]
for row in subprocess.check_output(['ps','-axo','command='],text=True).splitlines():
    if 'qemu-system-aarch64' in row and profile+'/output/disk-qemu' in row:
        raise SystemExit('Secure profile is running; stop it explicitly before rebuilding its disk')
CHECK_RUNNING
rm -f "$profile/.earshot-ready"
mkdir -p "$profile/local/snippets"
cp "$root/infra/vm/a64/local/options" "$profile/local/options"
cp "$root/infra/state/ssh/guest.pub" "$profile/local/ssh_ident.pub"
cat > "$profile/local/snippets/options.earshot" <<'EOT'
PROC_OPTIONS='-P31'
STARTUP_OPTIONS='-c ai:0x6'
EOT
cat > "$profile/local/snippets/ifs_files.earshot" <<'EOT'
[-optional] secpol.bin=/work/qnx/secure/secpol.bin
[-optional] bin/secpolpush
[-optional] bin/secpollaunch
[-optional] usr/bin/secpolcompile
[-optional] usr/sbin/slm
[-optional] bin/slmctl
[-optional] usr/lib/libexpat.so.2
[+optional] attach_probe.so=/work/qnx/build/attach_probe.so
EOT
rm -f "$profile/local/snippets/ifs_start.earshot"
cat > "$profile/local/snippets/startup_postfs.earshot" <<'EOT'
echo "Earshot AI confinement policy (development base role remains open)"
secpolpush || exit 1
EOT
# Preserve tested host keys so the app can use its dedicated known_hosts file.
if [[ ! -d "$profile/local/misc_files" ]]; then cp -R "$root/infra/vm/a64/local/misc_files" "$profile/local/misc_files"; fi
docker run --rm --platform linux/amd64 \
 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
 -v "$root:/work" -w /work/infra/vm/a64-secure "$QNX_HVF_IMAGE" bash -ec '
 source /root/qnx800/qnxsdp-env.sh >/dev/null
 secpolcompile -o /work/qnx/secure/secpol.bin /work/qnx/secure/earshot.policy
 mkqnximage --clean --force --noprompt --arch=aarch64le --type=qemu --part-sizes=full --data-size=512 --ssh-ident=/work/infra/state/ssh/guest.pub --secpol=no --policy=none --slm=no
 '
shasum -a 256 "$profile/output/ifs.bin" > "$profile/.earshot-ready"
printf 'Built %s; switch only after coordinating guest users, with infra/boot_qnx.sh --secure\n' "$profile"
