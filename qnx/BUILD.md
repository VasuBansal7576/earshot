# Build the QNX application

Start with the [host and licence guide](../BUILD.md). Use the **repository root** as the working directory. The default application build there uses `PIPELINE=real SAFETY=real AI=ort`. The lower-level makefile also supports diagnostic stubs.

```sh
make setup
make guest-test
make trace
```

The target is QNX SDP 8.0, little-endian AArch64, built with `qcc -Vgcc_ntoaarch64le`. The build container mounts the Mac SDK. [Makefile.guest](Makefile.guest) supplies the exact flags. Most core objects disable tree vectorization after a GCC 12 failure in the pipeline. The fitting object uses `-O3 -ftree-vectorize`. The [package manifest](../models/qnx_ort/PACKAGES.md) records the external runtime dependencies.

## Choose a task

| Goal | Command | Effect |
| --- | --- | --- |
| Rebuild after a source change | `make build` | Exports the runtime package, compiles the guest family and builds the spatial helpers. Leaves running services alone. |
| Install a changed build on the development guest | `make deploy` | Restarts the Earshot application on the development image. Stop audio and coordinate with anyone sharing the guest first. |
| Follow one real recovery | `make trace` | Terminates one BIG worker and writes a new private recording. See the [codelab](../docs/CODELAB.md). |
| Review existing evidence | `make audit` | Verifies published results on the host. |
| Run the original 18 targets from scratch | `make qualify` | Stages a fresh source tree, builds two images, runs the measurements and keeps its own results. |

The interactive image uses SSH 2222, audio 7000, controls 7001 and the optional speaker estimate on 7002. Qualification has its own development ports 12222 and 17000–17010. Its separate boot and endurance appliance needs exclusive access to ports 2233, 7100 and 7101. All QEMU forwards bind loopback. The [phone relay](../bridge/phone.py) is an explicit opt-in LAN step.

QPLMS manages the two independent speech workers in [workers.plms](workers.plms). The [security report](SECURE_STATUS.md) explains what the worker role actually denies. The interactive image retains a privileged development shell. Keep it isolated. Never commit the guest identity, SSH keys, images or licensed SDK.

[Wire format](PROTOCOL.md) · [VirtIO experiment](audio/README.md) · [Originally measured build](../docs/evidence/field/build.json) · [Historical integration report](REPORT.md)
