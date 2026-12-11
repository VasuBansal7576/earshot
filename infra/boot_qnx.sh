#!/bin/bash
# Boot the locally built ARM64 QNX guest on Apple Silicon. Quit: Ctrl-a x.
set -euo pipefail
infra=$(cd "$(dirname "$0")" && pwd)
source "$infra/env.sh"
image="$infra/vm/a64/output"
for required in ifs.bin disk-qemu; do
  [[ -f "$image/$required" ]] || { echo "Missing $image/$required; build the image first." >&2; exit 1; }
done
netdev='user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22'
for port in {7000..7010}; do
  netdev+=",hostfwd=tcp:127.0.0.1:$port-:$port"
done
export QEMU_HVF_LATENCY_QOS=1 QEMU_HVF_WFI_SPIN_US=200
exec "$QNX_HVF_HOME/install/bin/qemu-system-aarch64" \
  -M virt,gic-version=3 -accel hvf,kernel-irqchip=off \
  -cpu host -smp 4 -m 2G -display none -no-reboot -serial mon:stdio \
  -kernel "$image/ifs.bin" \
  -drive "file=$image/disk-qemu,format=raw,if=none,id=drv0" \
  -device virtio-blk-device,drive=drv0 \
  -netdev "$netdev" -device virtio-net-device,netdev=net0 \
  -object rng-random,filename=/dev/urandom,id=rng0 \
  -device virtio-rng-device,rng=rng0
