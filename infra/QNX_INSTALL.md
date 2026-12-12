# QNX SDP 8.0 Linux tools on this Mac

The compiler runs in an x86-64 Linux container. The AArch64 guest runs directly on the Mac. See [the recorded package identities](sdp8-packages.txt) and [build overview](../BUILD.md).

## One-time licensed preparation

Skip installation if the correct SDK and private licence directory are already in place. Review the [installer](install_sdp.py) before using it. It signs in to myQNX, accepts Software Center terms and activates **all deployed licences** on the account. Only use it if those actions match your intent and licence. With several licences or a managed installation, use the vendor's procedure to select the appropriate key.

From the repository root run

```sh
infra/start_colima.sh
source infra/env.sh
docker build --platform linux/amd64 -t earshot-qnx-host:22.04 -f infra/Dockerfile infra
infra/install_sdp.sh /absolute/path/to/private-qnx-options
```

The script mounts the SDK at `/root/qnx800` in the compiler container. It writes the SDK to `~/qnx800` on the Mac and uses `infra/state/license` for the private licence cache. The image builder needs aarch64le support, QEMU virt and VirtIO. The application also uses the QPLMS runtime and tools.

The credentials file must be owned by you, mode 600 or 400, and have exactly four
lines, in QNX's documented options-file format:

```text
-myqnx.user
YOUR_MYQNX_USERNAME
-myqnx.password
YOUR_MYQNX_PASSWORD
```

Create it privately outside the repository with an editor. Never paste its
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

The Python bootstrap uses QNX's login POST followed by this download, validates
the official size and MD5 over HTTPS before saving or executing it, and refuses
HTML. The vendor MD5 is an integrity check with no signature guarantee. If the
website requires MFA or changes its login flow, download this exact installer
through the authenticated official page into `infra/downloads/`, then rerun the
script. Never substitute the old SDP 7.x macOS `.pkg`. New QSC builds need a
fresh official URL, size and checksum. This script pins the release above.

The CLI comes with QSC. QNX documents this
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

The script requests these packages separately, verifies the installation and compiles an AArch64 smoke test. It skips the baseline installation if the SDK environment script already exists. Conservative updates may change the installed revisions. Compare your package list with the [recorded installation](sdp8-packages.txt).

## Vendor references

- [CLI syntax, @options_file, password logging and verification](https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/commandline_qsc.html).
- [QNX's four-line credential file example](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/cti/getting_started.html).
- [SDP baseline ID and licence deployment](https://qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/install.html).
- [Image-builder package ID](https://qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.2_prod_release_notes/8.0.2_host_tools.html).
- [QEMU startup and virtio package IDs](https://qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.1_prod_release_notes/8.0.1_device_drivers.html).
- [mkqnximage options](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html).
- [Linux QSC requirements](https://www.qnx.com/developers/articles/rel_7160_5.html).
- [SDP 8.0 GA requirements](https://qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/sdp8_rn.html).

Ubuntu 22.04 matches the documented x86-64 Linux host. Running those tools under Rosetta inside Colima on an Apple Silicon Mac is a local development arrangement outside the listed host configurations. The image builder creates the AArch64 guest from SDK packages. The separate x86 QEMU quick-start image is unnecessary.

Once the private SDK, licence cache and compiler image are ready, return to [setup](../BUILD.md). No account material is needed for the public audio demos or for `make audit`.
