# Earshot QNX infrastructure status

## Current result: installed and booted, 2026-12-11 23:00 IST

**QNX SDP 8.0 is installed in `/Users/vasu/qnx800`; QNX 8.0.0 aarch64le
booted under HVF, SSH works, cross-compiled hello world ran, and the requested
60-second FIFO timer sanity check completed.** The preparation and recovery
sections below are historical and are superseded by this result.

The user reset the account password manually and provided the private four-line
options file. No browser was used during installation. QSC authenticated and
activated the account's perpetual non-commercial single-user SDP 8.0 licence.
The credential file remains at `/Users/vasu/.config/earshot/myqnx.cred`, mode
600; its contents were not printed or copied. No Git commit was made.

### Installation and tool checks

From `/Users/vasu/Desktop/Earshot`, ran:

```sh
infra/install_sdp.sh /Users/vasu/.config/earshot/myqnx.cred
source infra/env.sh
docker run --rm --platform linux/amd64 \
  -v "$QNX_SDP:/root/qnx800" -v "$QNX_LICENSE:/root/.qnx" \
  "$QNX_HVF_IMAGE" bash -c \
  'source /root/qnx800/qnxsdp-env.sh >/dev/null; qcc -V; mkqnximage --help'
qnx-hvf image "$PWD/infra/vm/a64"
mkdir -p infra/bin
qnx-hvf cc infra/bin/hello infra/hello.c
qnx-hvf cc infra/bin/timer_sanity infra/timer_sanity.c -O2 -Wall -Wextra -Werror -pthread
```

The installer finished with exit 0 and `Verification complete: Errors: 0`.
Its compiler smoke test produced an ELF64 ARM AArch64 QNX executable and found
`startup-qemu-virt` and `devb-virtio`. The separate `qcc -V` / image-builder help
check exited 0 and listed:

```text
cc: targets available in /root/qnx800/host/linux/x86_64/etc/qcc:
    12.2.0,gcc_ntox86_64 (default)
    12.2.0,gcc_ntoaarch64le
    12.2.0,gcc_ntox86_64_cxx
    12.2.0,gcc_ntox86_64_gpp
    12.2.0,gcc_ntoaarch64le_cxx
    12.2.0,gcc_ntoaarch64le_gpp
```

Installed package identities (the full list is `infra/logs/sdp-packages.txt`):

```text
com.qnx.qnx800/8.0.0.00141T202311271501L
com.qnx.qnx800.host.linux.x86_64.gcc/12.2.0.01008T202610011452L
com.qnx.qnx800.host.mkqnximage/0.6.0.06031T202610011839L
com.qnx.qnx800.target.qemuvirt/0.2.1.00087T202507241124L
com.qnx.qnx800.target.driver.virtio/0.1.0.02005T202411230033L
```

This is the 8.0 baseline with conservative available updates, not a claim that
every package has the original GA version. QSC emitted a deprecated `-mirror`
warning and a `will not be updated, marking as root` message for the image
builder already supplied by the baseline; both operations exited 0 and final
verification reported zero errors. qcc noted `-pthread` is unnecessary on QNX;
the pthread test compiled and ran. `mkqnximage --help` output is saved in
`infra/logs/sdp-tools-verification.log`. Image build exited 0 and generated
`infra/vm/a64/output/ifs.bin` (9.4 MiB) and `disk-qemu` (602 MiB logical).
The installed image builder already includes `sshd-auth`, `sshd-session`, and
their explicit paths; no SSH workaround or SDK-file edit was needed.

For compiler containers, the working licence mount is
`infra/state/license:/root/.qnx`, with the default root home. Source the SDK's
`qnxsdp-env.sh` inside the container. A custom `/license` mount with a
`QNX_LICENSE` environment variable has not been validated. `infra/env.sh` and
`qnx-hvf cc` supply the tested mounts without passing myQNX credentials.

### Boot and guest checks

The one-command boot entry point is:

```sh
/Users/vasu/Desktop/Earshot/infra/boot_qnx.sh
```

The script invokes the previously verified QEMU 11.1.3 with
`-accel hvf,kernel-irqchip=off`, `-cpu host`, four vCPUs, 2 GiB RAM, userspace
GICv3, virtio block/network/RNG, and timing options
`QEMU_HVF_LATENCY_QOS=1 QEMU_HVF_WFI_SPIN_US=200`.
It forwards host **127.0.0.1:2222 to guest 22** and every host **127.0.0.1:7000
through 7010 to the same guest port**. All 11 application forwards were checked
end to end with a temporary guest TCP listener returning a distinct QNX marker
on each port; all passed and that listener exited. Existing macOS Control Center
also listens on wildcard port 7000; it was left unchanged, and the explicit
127.0.0.1:7000 route to this QNX guest passed the same check. Evidence:
`infra/logs/host-port-forwards.log`, `port-forward-verification.log`, and
`guest-port-probe.log`.

For console logging, the actual launch was:

```sh
script -q infra/logs/qnx-console.log infra/boot_qnx.sh
```

The guest remains running (QEMU PID 51794 at handoff); do not start a second
instance against the same image. Quit its console with Ctrl-a x. Startup printed
four `CPU ... PE is not awake` messages, then continued to `Startup complete`;
the guest shell, all four processors, SSH and the following programs worked.

SSH uses root, localhost port 2222 and the dedicated private key
`infra/state/ssh/guest`. The first connection used `StrictHostKeyChecking=accept-new`
with the private `infra/state/ssh/known_hosts`; later connections used `yes`.
Ran `uname -a; pidin info` over SSH; output:

```text
QNX noname 8.0.0 2026/10/30-09:09:47EDT QEMU_virt aarch64le
CPU:AARCH64 Release:8.0.0  FreeMem:1863MB/2048MB BootTime:Dec 11 17:26:08 UTC 2026
Processes: 20, Threads: 133
Processor1: 1628372992 Unknown 0MHz FPU
Processor2: 1628372992 Unknown 0MHz FPU
Processor3: 1628372992 Unknown 0MHz FPU
Processor4: 1628372992 Unknown 0MHz FPU
```

`pidin`'s Unknown/0MHz fields are what this virtual platform reports, not a
measured host CPU frequency. Raw identity output: `infra/logs/guest-identity.log`.

### Hello world and 60-second timer sanity result

The binaries were cross-compiled by qcc in the x86_64 container, copied to the
guest with SCP, then executed inside QNX:

```sh
scp -O -P 2222 -i infra/state/ssh/guest -o BatchMode=yes \
  -o ConnectTimeout=10 -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=infra/state/ssh/known_hosts \
  infra/bin/hello infra/bin/timer_sanity root@127.0.0.1:/tmp/
ssh -p 2222 -i infra/state/ssh/guest -o BatchMode=yes \
  -o ConnectTimeout=10 -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=infra/state/ssh/known_hosts root@127.0.0.1 \
  'chmod 755 /tmp/hello /tmp/timer_sanity; /tmp/hello && /tmp/timer_sanity'
```

Exit status 0; output saved in `infra/logs/guest-sanity.log`:

```text
Hello from QNX 8.0 aarch64le!
policy=SCHED_FIFO priority=20 clock=CLOCK_MONOTONIC resolution_ns=1000000
period_ns=6000000 samples=10000 elapsed_ns=60000617000
late_gt_1ms=9 late_gt_6ms=0 early=0 max_lateness_ns=3115959 mean_lateness_ns=602319
```

`infra/timer_sanity.c` creates an explicitly scheduled FIFO thread at priority
20 and verifies its effective policy. It uses absolute CLOCK_MONOTONIC
`clock_nanosleep` deadlines at 6 ms intervals, restarts interrupted sleeps, and
measures each return against its original deadline. It records all 10,000
deadlines, including catch-up returns if any; it does not skip missed periods.
It performs no per-iteration logging. Measured elapsed time: **60.000617 s**;
**9/10,000 wake-ups >1 ms late**, **0 >6 ms**, maximum **3.115959 ms**, mean
**0.602319 ms**, no early returns. This is one internal sanity run with the
guest's unchanged 1 ms clock resolution and non-isolated host workload.
No model compute or audio-path timing result is implied.

The test sources are `infra/hello.c` and `infra/timer_sanity.c`; generated
binaries and guest images are ignored by Git. QSC's private diagnostic logs
contained zero occurrences of the supplied password when checked after install;
HTTP authentication diagnostics and licence identifiers were redacted from
those generated logs. The original credential file was retained unchanged.

## Historical preparation and recovery record

Prepared and verified on 2026-12-11, approximately 22:25 IST, on the M4 MacBook
Air with macOS 26.2 (25C56). No Git commit was made. Source/scripts/notes and
downloaded QEMU are under this project's `infra/`; the explicitly requested
Homebrew installation, Colima VM and `~/qnx800` are outside it.

## Installed and verified

Homebrew command output:

```text
$ brew list --versions colima docker lima glib pixman libslirp swtpm cmake
cmake 4.5.1
colima 0.10.3
docker 29.10.2
glib 2.90.2
libslirp 4.9.8
lima 2.3.1
pixman 0.46.4
swtpm 0.10.2_1
```

Colima profile `earshot` is running: ARM64, VZ/Virtualization.framework,
Rosetta enabled, 4 vCPUs, 6 GiB RAM, 35 GiB sparse data disk, 20 GiB sparse root
disk, virtiofs. Only `~/qnx800` and `/Users/vasu/Desktop/Earshot` are mounted,
both writable. Docker context is `colima-earshot`; source `infra/env.sh` to
select it for your shell. No global Docker context change or login service was
enabled. Docker daemon reports `aarch64 29.5.2`.

```text
$ colima -p earshot ssh -- cat /proc/sys/fs/binfmt_misc/rosetta
enabled
interpreter /mnt/lima-rosetta/rosetta
flags: OCF
```

An amd64 Ubuntu 22.04 container ran and accessed both bind mounts:

```text
$ docker run --rm --platform linux/amd64 [SDK and project mounts] ubuntu:22.04 [checks]
x86_64
amd64
project-mount-ok
sdp-mount-write-ok
```

The first Docker Hub pull failed with an anonymous-token EOF; the retry succeeded.
The successful Ubuntu manifest digest was
`sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb`.

Built `earshot-qnx-host:22.04` from `infra/Dockerfile`, image ID
`sha256:58276ee871f255bac747a72a5b7f444464fbb67a8bfa6c0b9a610449c3ee6438`.
No proprietary QNX content or credentials are in the image. Runtime check:

```text
x86_64
amd64
Python 3.10.12
cmake version 3.22.1
1.10.1
/usr/bin/curl
/usr/bin/cpio
/usr/bin/xvfb-run
/usr/bin/ssh
/usr/bin/file
in-memory-options-ok
```

The last line comes from a subprocess reading a non-secret anonymous memory
file via its parent process's `/proc/PID/fd/FD`, the mechanism used for QSC's
options file. Bash syntax and Python AST parsing passed. Actual QSC credential
parsing, bundled Java and compiler dependencies remain untested until download.

The qnx-hvf repository is cloned into `infra/vendor/qnx-hvf` at
`afdd0109847ec7af018ff1d711a466ab19f16110`; its entire README and Apache-2.0
LICENSE were read. The upstream prebuilt QEMU release was downloaded and its
published SHA-256 verified by `qnx-hvf qemu --download`. QEMU itself and its
patches use GPL-2.0-or-later. Binary verification:

```text
$ file infra/qnx-hvf-runtime/install/bin/qemu-system-aarch64
Mach-O 64-bit executable arm64
$ qemu-system-aarch64 --version
QEMU emulator version 11.1.3
$ qemu-system-aarch64 -accel help
Accelerators supported in QEMU binary:
hvf
tcg
```

`codesign -d --entitlements -` showed `com.apple.security.hypervisor=true`.
`otool -L` resolved the Hypervisor framework and Homebrew glib/pixman/libslirp
paths. A real HVF initialization was run with:

```sh
qemu-system-aarch64 -M virt,gic-version=3 -accel hvf,kernel-irqchip=off \
  -cpu host -smp 4 -m 512M -display none -nodefaults -S -monitor stdio
# Sent: info status, then quit
```

Result: `VM status: paused (prelaunch)`, exit status **0**. No guest image was
loaded. This verifies that HVF initializes on this Mac, not that QNX boots or
meets the model timing gate.

A dedicated local ed25519 SSH key was generated at `infra/state/ssh/guest`,
private mode 600, public key `guest.pub`. Public fingerprint:
`SHA256:EhIPd9k5lY0DLZ7UTY9alPNOXGKvoKQJxcayl78BHZs`.
`infra/env.sh` configures qnx-hvf to use this pair. It is ignored by Git. No
previous default key existed. Share source/build subdirectories with the guest,
not the project root containing private state.

Raw command/build logs are in `infra/logs/`: `colima-start.log`,
`amd64-container-retry.log`, `docker-build.log`,
`host-container-verification.log`, `qemu-download.log`, `hvf-smoke.log`,
`rosetta.log`. They contain no myQNX login attempt or credential input.

## The myQNX boundary and remaining work

1. **Requires myQNX login:** `infra/install_sdp.sh /absolute/path/to/private-qnx-options`.
   Its first authenticated operation is the QNX web login for the Software Center
   Linux installer download. If that installer has already been downloaded and
   validated manually, the first authenticated operation is QSC licence sync and
   activation instead. The unauthenticated download test returned 28,680 bytes
   of HTML; it was renamed `infra/downloads/qsc-unauthenticated-response.html`
   and never executed.
2. The same script installs QSC 2.0.4, activates the already-deployed licence,
   installs SDP 8.0 and the image-builder/QEMU/virtio packages, verifies packages,
   and cross-compiles an AArch64 smoke program. **None of those operations ran.**
   The Mac's `~/qnx800` exists but is empty. The active licence is user-provided
   context, not something this preparation independently verified.
3. After success, source `infra/env.sh`, run `qnx-hvf doctor`, build an image
   with `qnx-hvf image "$PWD/infra/vm/a64"`, and boot with
   `qnx-hvf run "$PWD/infra/vm/a64" --timing`. Run the hello/SSH checks and the
   Earshot compute/timer gates on this M4. Check the documented newer OpenSSH
   image workaround if SSH fails. Image build/boot, guest networking and
   near-native workload performance are **not yet verified**.

See [QNX_INSTALL.md](QNX_INSTALL.md) for official QNX URLs, exact unattended
syntax, safe credential file format and continuation commands. See
[QNX_HVF_NOTES.md](QNX_HVF_NOTES.md) for exact mkqnximage/QEMU devices, GIC,
disk/network settings, upstream measurements and known issues.

The old `~/.colima` data was inspected before installation: an orphaned 60 GiB
logical disk consuming about 2.5 GiB physically, network metadata and keys, but
no complete existing profile. It was preserved without reuse or replacement.
The new profile has its own disk and configuration. The old SDP 7.x macOS
installer in Downloads was not run.

## Disk and resource budget

Measured after building the host image: `du -sh infra` **37 MiB**;
`du -sh ~/.colima` **6.0 GiB** including the old 2.5 GiB data;
`du -sh ~/qnx800` **0 bytes**; `df -h .` **67 GiB available**, versus
74 GiB initially. Docker reported two images using **1.059 GB**, no containers
or volumes. Brew/Colima downloads and caches also contribute to the change.
These are snapshots; APFS allocation and cache growth can change them.

Planning estimates, not installation measurements: allow **10–20 GiB** for a
full SDP target/toolchain baseline, **2–6 GiB** for QSC/package download caches,
and **1–3 GiB per generated guest image** depending on system/data sizing.
The prebuilt QEMU avoids a source build's additional roughly 2 GiB workspace.
Budget about **15–30 GiB more** for the licensed install, cache and first guest;
AI models/build outputs are additional. Colima's 35+20 GiB disk capacities are
sparse limits, not an immediate 55 GiB allocation; the host-bound SDK consumes
Mac disk directly. Keep at least 15 GiB host free during installation.

The 6 GiB build VM and 2 GiB QNX guest fit the 16 GiB machine with limited
headroom for large AI workloads. Rosetta translates only the Linux x86_64 host
tools; QNX aarch64 runs directly through HVF on the Mac. This avoids emulating
an entire x86 kernel. The VM is left running; stop it with
`colima stop earshot` when not building.

## Account recovery attempt, 2026-12-11

Read `install_sdp.sh`, `QNX_INSTALL.md`, this status file, and
`QNX_HVF_NOTES.md` before attempting recovery. The T3 preview browser had no
authenticated Gmail session (the account-address route returned Temporary Error
404; `/mail/u/0/` redirected to Gmail's public signed-out page). Native Mac
Chrome was then accessed through Computer Use and showed the signed-in Google
account `bansalv8198@gmail.com`. Only the QNX sender search was opened; no
message was opened or modified.

The native Chrome myQNX recovery form at
`https://www.qnx.com/account/forgot.html` has the account email filled in.
**The reset request was not submitted.** The form says it generates and emails
a new temporary password. The Computer Use tool's returned instructions require
a user hand-off for changing passwords, including user entry, confirmation, and
submission of the new credential. No browser takeover API was exposed for the
native-app fallback. Recovery is pending that manual step, not a demonstrated
QNX-site or mailbox failure. The native Chrome recovery and Gmail search tabs
were left open for continuation; temporary T3 preview tabs were closed.

No password was generated, read, changed, or saved. The requested file
`/Users/vasu/.config/earshot/myqnx.cred` does not exist. The account's deployed
licence was not verified. SDP installation was not started;
`~/qnx800/qnxsdp-env.sh` remains absent. No image was built or booted, no
`uname`, `pidin`, or guest hello-world result exists, and no `boot_qnx.sh` was
created because no boot command has been tested. No Git commit was made.
