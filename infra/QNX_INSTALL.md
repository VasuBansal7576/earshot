# QNX SDP 8.0 Linux tools on this Mac

Prepared 2026-12-11. The authenticated steps below have **not** run.

## Continue after myQNX login is available

From `/Users/vasu/Desktop/Earshot`:

```sh
infra/start_colima.sh
source infra/env.sh
docker build --platform linux/amd64 -t earshot-qnx-host:22.04 -f infra/Dockerfile infra
infra/install_sdp.sh /absolute/path/to/private-qnx-options
```

The final command authenticates, accepts the Software Center installer terms,
activates the account's deployed licences (`-syncLicenseKeys -activateAll`),
downloads SDP packages, and installs to the Mac's `~/qnx800`.
Use this with the stated single active non-commercial licence. An account with
multiple deployed licences should select a particular key instead of activateAll.
No login was attempted during preparation.

The credentials file must be owned by you, mode 600 or 400, and have exactly four
lines, in QNX's documented options-file format:

```text
-myqnx.user
YOUR_MYQNX_USERNAME
-myqnx.password
YOUR_MYQNX_PASSWORD
```

Create it privately outside the repository with an editor; never paste its
contents into a shell command, transcript or Git. The script validates it without
sourcing it, sends it on Docker stdin, and uses an anonymous Linux memory file
through `/proc/<pid>/fd/<fd>` for QSC's `@options_file`. It makes no second disk
copy and puts no credential value in arguments or environment variables. Web
cookies and the login response stay in memory. Vendor command output is buffered
and credentials are redacted before display. QSC's own options-file mechanism is
documented to avoid its cleartext command-line password log. QSC cache, installed
licences and activation state persist under `infra/state/` (ignored by Git).

## Official download and CLI

[QSC download group](https://www.qnx.com/download/group.html?programid=29178)
is the official entry point after signing in to myQNX. Choose Linux x86_64.
[The 2.0.4 Linux release page](https://get.qnx.com/download/feature.html?programid=79441)
identifies build **202501021438**, file
`qnx-setup-2.0.4-202501021438-linux.run`, 104,701,288 bytes, MD5
`bca161a97ab3e14189cf8e7c8227fb7d`. Its Download Now route is:

<https://www.qnx.com/download/download/79441/qnx-setup-2.0.4-202501021438-linux.run>

An unauthenticated request here returned 28,680 bytes of HTML, not the installer.
The Python bootstrap uses QNX's login POST followed by this download, validates
the official size and MD5 over HTTPS before saving or executing it, and refuses
HTML. MD5 is the checksum QNX publishes here, not a modern signature. If the
website requires MFA or changes its login flow, download this exact installer
through the authenticated official page into `infra/downloads/`, then rerun the
script. Never substitute the old SDP 7.x macOS `.pkg`. New QSC builds need a
fresh official URL, size and checksum; this script pins the verified page above.

The CLI is **part of QSC**, not a separate installer. QNX documents this
unattended bootstrap:

```sh
./qnx-setup-2.0.4-202501021438-linux.run force-override disable-auto-start agree-to-license-terms /work/infra/state/qsc
# Result: /work/infra/state/qsc/qnxsoftwarecenter/qnxsoftwarecenter_clt
```

Reference: [unattended Linux installation](https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.inst_larg_org/topic/create_headless_installation_linux_macos.html).
The password authentication sample there uses curl and a persistent cookie file;
our bootstrap keeps the cookie in memory and does not use verbose curl.

The script invokes these documented operations (`QSC` denotes that CLI and
`OPTIONS` the in-memory options file):

```sh
QSC @OPTIONS -syncLicenseKeys -activateAll
QSC @OPTIONS -mirror
QSC @OPTIONS -destination /root/qnx800 -setPolicy=conservative -installBaseline com.qnx.qnx800
QSC @OPTIONS -destination /root/qnx800 -installPackage com.qnx.qnx800.host.mkqnximage
QSC @OPTIONS -destination /root/qnx800 -installPackage com.qnx.qnx800.target.qemuvirt
QSC @OPTIONS -destination /root/qnx800 -installPackage com.qnx.qnx800.target.driver.virtio
QSC -destination /root/qnx800 -listInstalled
QSC -destination /root/qnx800 -verifyInstallation
```

These are separate invocations, not repeated `-installPackage` arguments in one
invocation. A full baseline resolves the target/toolchain dependencies, including
aarch64. No unverified architecture-only package ID is assumed. After installing,
the script requires `qcc -Vgcc_ntoaarch64le` to produce an AArch64 ELF, plus
`startup-qemu-virt` and `devb-virtio` in `target/qnx/aarch64le`. It fails rather
than declaring success if the account's current repository is missing dependencies.
`conservative` installs available baseline updates initially; this is an 8.0
family installation, not a frozen GA patch set. Save the installed package list
and export a patch set after successful installation for reproducibility.

Official references:

- [CLI syntax, @options_file, password logging and verification](https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/commandline_qsc.html).
- [QNX's four-line credential file example](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/cti/getting_started.html).
- [SDP baseline ID and licence deployment](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/install.html).
- [Image-builder package ID](https://qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.2_prod_release_notes/8.0.2_host_tools.html).
- [QEMU startup and virtio package IDs](https://qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.1_prod_release_notes/8.0.1_device_drivers.html).
- [mkqnximage options](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html).
- [Linux QSC requirements](https://www.qnx.com/developers/articles/rel_7160_5.html).
- [SDP 8.0 GA requirements](https://qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/sdp8_rn.html).

QNX supports x86 Linux hosts, not ARM Linux or macOS. Rosetta makes this a
practical local development arrangement; it does not turn it into a QNX-supported
ARM host. Ubuntu 22.04 matches both the GA SDP and QSC host lists. The Dockerfile
provides the upstream qnx-hvf dependency set plus compatibility runtime libraries;
QSC, qcc and mkqnximage runtime dependencies cannot be fully verified until the
authenticated download succeeds. No Linux QEMU/libvirt/KVM is required to build
the image and boot it separately on the Mac with HVF.

Do not install `com.qnx.qnx800.quickstart.qemu` for this workflow: the official
[QEMU quick-start route](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti_qemu/getting_started.html)
is a separate reference-image workflow. Here mkqnximage creates aarch64 output
from the installed SDK and QEMU board packages; the x86 quick-start image is not
the HVF ARM guest.
