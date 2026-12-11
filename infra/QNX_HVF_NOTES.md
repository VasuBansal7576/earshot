# qnx-hvf notes for Earshot

Read the entire upstream README and relevant CLI/codelab on 2026-12-11.
Checkout: `infra/vendor/qnx-hvf`, commit
`afdd0109847ec7af018ff1d711a466ab19f16110`.
[README](https://github.com/zzunkie/qnx-hvf/blob/afdd0109847ec7af018ff1d711a466ab19f16110/README.md),
[CLI](https://github.com/zzunkie/qnx-hvf/blob/afdd0109847ec7af018ff1d711a466ab19f16110/bin/qnx-hvf),
[codelab](https://github.com/zzunkie/qnx-hvf/blob/afdd0109847ec7af018ff1d711a466ab19f16110/codelab/run-qnx-8-aarch64-on-apple-silicon-with-hvf.md).

## Licence and binary provenance

The tool/tests are Apache-2.0; the complete LICENSE was inspected. The patches
and prebuilt **QEMU** follow QEMU's GPL-2.0-or-later, not Apache-2.0. The release
includes COPYING/LICENSE and publishes the corresponding patched source.
[Release](https://github.com/zzunkie/qnx-hvf/releases/tag/qemu-11.1.3-hvf):
`qemu-11.1.3-hvf-macos-arm64.tar.gz`, 6,075,799 bytes, SHA-256
`5879a50de76d27791c48d4e53bbd8aeefdd3da42b27ee9ffded7bcc517c5484a`.
The upstream download command checked that hash before extraction. GitHub release
metadata is saved in `infra/downloads/qnx-hvf-release.json`.

Installed using `QNX_HVF_HOME=$PWD/infra/qnx-hvf-runtime
infra/vendor/qnx-hvf/bin/qnx-hvf qemu --download`. Executable:
`infra/qnx-hvf-runtime/install/bin/qemu-system-aarch64`.
It runs on this M4/macOS 26.2: version 11.1.3, arm64 Mach-O, accelerators hvf/tcg,
hypervisor entitlement present. A paused four-vCPU HVF machine initialized and
quit with status 0. This proves HVF initialization, not QNX boot or performance.

## Build and boot after SDP installation

```sh
cd /Users/vasu/Desktop/Earshot
source infra/env.sh
qnx-hvf doctor
qnx-hvf image "$PWD/infra/vm/a64"
qnx-hvf run "$PWD/infra/vm/a64" --smp 4 --mem 2G --timing
# Another terminal, after sourcing infra/env.sh:
qnx-hvf ssh
qnx-hvf cc infra/hello infra/vendor/qnx-hvf/examples/hello.c
qnx-hvf exec ./infra/hello
# Quit console: Ctrl-a x
```

A dedicated ed25519 key pair was generated at `infra/state/ssh/guest` and
`guest.pub` (no pre-existing default SSH key was present). `infra/env.sh` sets
`QNX_HVF_SSH_KEY` to this public key. The helper places only the public key in
the image and uses the adjacent private key for Mac SSH/SCP. This local test key
has no passphrase and its private file has mode 600; state is ignored by Git.
Do not share the project root or `infra/state` into the QNX guest: share only
the source/build directory needed with `--share DIR`. The example above uses
SCP without NFS, so the private key/licence state stays outside the guest.

The helper mounts the Mac SDK as `/root/qnx800`, licences as `/root/.qnx`, and
image directory as `/img` in the x86_64 container. Its exact image command is:

```sh
source /root/qnx800/qnxsdp-env.sh
cd /img
mkqnximage --type=qemu --arch=aarch64le --noprompt --ip=dhcp \
  --ssh-ident=/ssh_ident.pub --data-size=512 --build
```

Additional `qnx-hvf image` arguments pass through before `--build`. Output is
`output/ifs.bin` and raw `output/disk-qemu` with boot/system/data partitions.
`--data-size=512` is MB of data partition, not the complete disk size. Do not use
the generated Linux run script to start the Mac guest. The helper executes:

```sh
qemu-system-aarch64 -M virt,gic-version=3 \
  -accel hvf,kernel-irqchip=off -cpu host -smp 4 -m 2G \
  -display none -no-reboot -serial mon:stdio \
  -kernel /IMAGE/output/ifs.bin \
  -drive file=/IMAGE/output/disk-qemu,format=raw,if=none,id=drv0 \
  -device virtio-blk-device,drive=drv0 \
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 \
  -device virtio-net-device,netdev=net0 \
  -object rng-random,filename=/dev/urandom,id=rng0 \
  -device virtio-rng-device,rng=rng0
```

The GIC is QEMU's userspace GICv3. Apple's in-kernel GIC does not boot this QNX
configuration according to upstream. Disk/network/rng use virtio MMIO devices;
the RNG supplies entropy needed by io-sock. User networking gives DHCP/NAT
(normally guest 10.0.2.15, gateway 10.0.2.2) and localhost-only SSH port 2222.
Change it with `--ssh-port PORT` and set `QNX_HVF_PORT=PORT` in other terminals.
No bridge, privileged networking, tap or Linux KVM is involved.

`--share DIR` serves NFSv3 from the Mac as the current user using Python and nc.
QEMU guest-forwards 10.0.2.100 ports 111/2049 to the local server; QNX `fs-nfs3`
mounts each directory read-write at its Mac path after SSH becomes available.
Sharing uses neither macOS's system NFS configuration nor root. Use a path
without spaces; the upstream shell implementation splits shared paths on spaces.

`--tpm` optionally starts Homebrew swtpm with persistent state in IMAGE/tpm and
adds `-chardev socket,id=chrtpm,path=SOCKET -tpmdev
emulator,id=tpm0,chardev=chrtpm -device tpm-tis-device,tpmdev=tpm0,ppi=off`.
PPI must be off for 16 KiB host pages; the register window is at 0x0c000000.
TPM is not required for this console/network guest. swtpm is installed here.

## What upstream measured

These are the author's results, **not measurements on this M4**. On an M5 Max,
four-vCPU QNX image, host load 2–5, five 14-second runs of a 1 kHz SCHED_FIFO
high-resolution timer loop:

- Original WFI after boot patches: median lateness 671–809 µs; 6,369–6,779 of
  14,000 periods missed; QEMU process CPU 4–7%.
- Timer deadline patch: 345–359 µs; 2–138 misses; CPU 3–7%.
- With latency QoS: 216–232 µs; 13–160 misses; CPU 4–7%.
- `--timing`: 14–16 µs; 2–82 misses; CPU 7–18%.
- Never sleeping: 18–21 µs; 1–141 misses; CPU 328–391%.

`--timing` sets `QEMU_HVF_LATENCY_QOS=1` and
`QEMU_HVF_WFI_SPIN_US=200`, spinning up to the last 200 µs before a guest timer
deadline. Default behavior includes the deadline patch but no spin/QoS setting.
Direct CPU execution motivates near-native compute expectations; upstream does
not supply an Earshot AI benchmark or establish a hard real-time guarantee.
The under-3-ms model compute gate still must run on this M4.

Upstream additionally reports 11/11 NFS share checks, 70/70 hang classifications
over five rounds on each tested route, 25/25 inversion checks, a 33-second setup
with QEMU already present, and 90/90 cmocka tests after correcting a cmocka
source-location layout bug (89/90 before). These were not rerun here.

## Fixes and known limitations

QEMU patches 0001–0003 expose the GIC CPU ID field correctly; 0004 decodes
pre/post-indexed and paired MMIO loads/stores whose abort lacks ISV syndrome;
0005 fixes WFI timer wake-up routing; 0006 adds optional timing settings.
Stock QEMU's startup assertion/GIC failure is why this release is used.

Guest boot, compiler licensing, networking, SSH, NFS, timers and audio are all
pending the SDP install. The upstream run command supplies no audio device or
Earshot audio bridge. Timing on an M5 Max/macOS 27.2 does not establish timing
on this M4/macOS 26.2. Host load and thermal behavior remain relevant.

For newer baseline OpenSSH packages, QNX documents an image fix: add
`procmgr_symlink /system/bin/sshd-auth /usr/libexec/sshd-auth` to
`local/snippets/ifs_env.custom` and `bin/sshd-auth=usr/libexec/sshd-auth` to
`local/snippets/system_files.custom`, then rebuild. Check the installed image
builder first to avoid duplicate entries. See
[official OpenSSH update notes](https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.5_prod_release_notes/8.0.5_networking.html).

Upstream hang diagnostics need pidin/dumper/tracelogger and matching symbols.
Missing trace events yield uncertain receiver/cycle reports; unmatched library
unwind data can need the AArch64 frame-record fallback. Parallel inversion
tests are serialized to give each test its own trace. These are diagnostic
limitations, not evidence that Earshot's safety requirements are met.
