# Earshot’s QNX guest on Apple Silicon

The [build guide](../BUILD.md) uses [foundation.py](foundation.py) to prepare the original qnx-hvf executable, dedicated SSH identity and the base QNX image. The [recorded host and package versions](STATUS.md) describe the working test system.

## Inputs

* [qnx-hvf](https://github.com/zzunkie/qnx-hvf/tree/afdd0109847ec7af018ff1d711a466ab19f16110) at `afdd0109847ec7af018ff1d711a466ab19f16110`. [CLI](https://github.com/zzunkie/qnx-hvf/blob/afdd0109847ec7af018ff1d711a466ab19f16110/bin/qnx-hvf) and [upstream codelab](https://github.com/zzunkie/qnx-hvf/blob/afdd0109847ec7af018ff1d711a466ab19f16110/codelab/run-qnx-8-aarch64-on-apple-silicon-with-hvf.md).
* [qemu-11.1.3-hvf release](https://github.com/zzunkie/qnx-hvf/releases/tag/qemu-11.1.3-hvf), `qemu-11.1.3-hvf-macos-arm64.tar.gz`, SHA-256 `5879a50de76d27791c48d4e53bbd8aeefdd3da42b27ee9ffded7bcc517c5484a`. The pinned downloader checks the archive before extraction.
* Executable SHA-256 `31ffeb9f555d8ceee48643148ab4ea28f5b1a2a22ee2ecd87597284bfb4644c8`. The [host check](foundation.py) checks the digest and the source checkout before use.
* The qnx-hvf tool and tests use Apache-2.0. QEMU and its patches use GPL-2.0-or-later. The release publishes the corresponding QEMU source. No SDK, licence files, guest images, host keys or emulator binaries ship here.

## Guests

`make setup` creates missing prerequisites after the licensed step. It invokes the equivalent of these commands on a fresh host with a dedicated public key. Do not rebuild any mounted image.

```sh
source infra/env.sh
qnx-hvf qemu --download
qnx-hvf image "$PWD/infra/vm/a64"
```

Inside the x86-64 Linux compiler container the CLI mounts the Mac SDK, licence cache, base image directory and public key, then runs

```sh
source /root/qnx800/qnxsdp-env.sh
cd /img
mkqnximage --type=qemu --arch=aarch64le --noprompt --ip=dhcp \
  --ssh-ident=/ssh_ident.pub --data-size=512 --build
```

The data partition is 512 MiB. Earshot uses this base image's options and SSH host keys when building the [secure development guest](../qnx/secure/build.sh) and [autostarting appliance](../qnx/secure/appliance.sh). Each has its own kernel image and disk. The public Ed25519 host key in `local/misc_files` pins the loopback SSH identity before any connection. A changed identity is an error. Keep the private test keys outside published files.

The [launcher](../qnx/cold_boot.py) uses the QEMU virt board, user-space GICv3, four host-model CPUs, 2 GiB, HVF and virtio MMIO devices for disk, networking and randomness. QEMU forwards only the specified loopback ports. The ordinary interactive boot uses the latency and vCPU quality-of-service options plus a 250 µs WFI spin limit. See the [profile table](STATUS.md).

## What this setup measures

The QNX guest does the audio processing. The Mac supplies a bridge for files and local microphones. A separate [virtual sound card experiment](../qnx/audio/README.md) exercises actual guest VirtIO descriptors. The optional [scheduling experiment](hvf/README.md) uses an isolated emulator build. All timing results are observations on this Mac. Host load, power state and dispatch can change them.
