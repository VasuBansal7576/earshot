# Build and run

QNX SDP8.0, `qcc -Vgcc_ntoaarch64le`, little-endian ARM64 target. The tested Mac
host uses Colima's amd64 compiler container through `infra/env.sh`. No SDK or
licence files are copied into a public container image.

From `qnx/`:

```sh
make qnx PIPELINE=real SAFETY=real AI=ort
make deploy PIPELINE=real SAFETY=real AI=ort
make demo SCENE=talk_with_friend
make stop
make trace-pull
```

`make deploy` builds, stops only Earshot services, copies the binaries and phone
HTML, installs `models/qnx_ort/production.tar` under `/data/earshot`, and starts
`/data/earshot/start.sh`. It never reboots the guest. No runtime dependency on
`/tmp/models` remains. Generate the model bundle according to the model team's
`models/qnx_ort/README.md` if it is absent. The bundle's real dependency licences
are in `models/qnx_ort/PACKAGES.md`; it is not uniformly MIT.

The defaults are the explicit original stub build. To reproduce that mode:
`make deploy PIPELINE=stub SAFETY=stub AI=stub`. Independent combinations
`PIPELINE=real|stub`, `SAFETY=real|stub`, `AI=ort|stub` are supported. A real-AI
build starts big (FIFO20, cores1–2) and small (FIFO21, core3) with separate rings
under the two components in `workers.plms` on the secure image. Stub AI defaults to1000us extra compute;
set `AI_COMPUTE_US=12000 /data/earshot/start.sh` after stopping the stack to force
misses. Real AI defaults to no artificial occupation. `runtime.conf` records
the deployed build choices. Header ABIs are in `qnx/include/`.

For silent capture and tests, use:

```sh
../world/.venv/bin/python ../bridge/earshot_world.py --scene talk_with_friend --seconds 60 --no-play --capture ../bridge/out/manual
../world/.venv/bin/python acceptance.py --name manual-kills --seconds 60 --kills 20
../world/.venv/bin/python run_real_acceptance.py
```

Playback is enabled only in `make demo` / bridge without `--no-play`. It uses the
Mac's current default CoreAudio device. Connect/select the intended Bluetooth
earbuds before the on-camera demo. Automated development never played audio.
`--mic` uses the Mac mono microphone, duplicated to stereo, and explicitly labels
real-room capture with no ground truth. Microphone permission, acoustic latency
and Bluetooth playback are not validated by the silent tests.

The standard image initially lacks the multi-CPU cluster needed for mask0x6;
the runtime logs a temporary core1-only fallback. The tested secure development
profile defines that cluster and an unprivileged priority ceiling of30:

```sh
# Building is allowed only while the secure profile is stopped.
./secure/build.sh
../infra/boot_qnx.sh --secure
```

Coordinate before stopping any shared guest. `boot_qnx.sh` adopts an existing
QEMU instead of starting a second, writes `infra/state/qemu.pid`, and detaches
new launches from the caller. It refuses to switch a running standard guest
with `--secure`. QEMU diagnostics and serial output are in `infra/logs/qemu.log`
and `qemu-console.log`; local recovery sockets are in `infra/state/`. Read
`SECURE_STATUS.md` for policy scope, actual denials and the historical boot fixes.
The secure profile deliberately keeps base services permissive; it confines AI,
it is not a production hardening claim. The default real build deploys QPLMS from the local SDP. Stub and artificial-delay tests keep the custom supervisor. Use `make restart` at the repo root to check transitions.

A QNX GCC12 vectorizer internal compiler error was observed in core/pipeline.c.
The QNX makefile uses `-fno-tree-vectorize` for core objects only; core source is
unchanged by that workaround. Portable core sources remain owned by `core/`.
The QNX application contains no host DSP shortcut: real mode runs both neural
models and every DSP/output stage in the guest.
