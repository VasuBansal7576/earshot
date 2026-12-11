# Build and reproduce Earshot

Earshot is a research prototype using simulated scenes. These are the recorded build/run commands, collected from the linked scripts and reports; this document is not a claim that a fresh machine has been tested. Application measurements concern Earshot, not QNX benchmarks or OS comparisons. Read [LIMITS](LIMITS.md), [CREDITS](CREDITS.md), and the [rules check](docs/RULES_CHECK.md).

## Try the result first

Open the [listening room](https://vasubansal7576.github.io/earshot/site/) or open `site/index.html` directly in a browser. The comparison clips, score chart and crash replay work from a checkout without packages, a cloud account or QNX. The separate audio lab needs HTTP. [Map from clips to measurements](docs/evidence/README.md)

### With an already running real QNX guest

From the repository root on the Mac, use Python 3.12 or 3.13. The controller must be available on loopback port 7001 and its audio service on 7000. Leave the audio bridge idle before starting another run.

```sh
python3 -m venv bridge/.venv
bridge/.venv/bin/python -m pip install -r bridge/requirements.txt
./Listen.command
```

Choose **Use kitchen sample** or **Choose audio**. The browser decodes up to 12 seconds for playback through the guest. Use a short file under 20 MB. Original and returned levels can differ. Start with low playback volume. Close the local service with Control-C. No microphone or remote upload is needed. The bridge removes temporary WAVs when each request finishes. The guest can retain application telemetry.

For a repeatable silent check without the UI, run this from the repository root after installing the bridge dependencies.

```sh
bridge/.venv/bin/python bridge/earshot_world.py --wav site/listen/kitchen.wav --seconds 6 --no-play --capture bridge/out/kitchen-check
```

Inspect `bridge/out/kitchen-check/summary.json` for 1,000 received blocks, zero sequence errors, the real pipeline and the ONNX Runtime engine. Compare with the [recorded result](docs/evidence/kitchen-run.json). This path skips the world generator and its asset downloads. It does require the guest application and model bundle described below.

## Declared environment

| Component | Recorded identity and source |
|---|---|
| Host | Apple M4 MacBook Air, macOS 26.2; Colima ARM VM with Rosetta running Linux x86_64 Ubuntu 22.04 compiler containers ([infra status](infra/STATUS.md)) |
| QNX | SDP 8.0, baseline `com.qnx.qnx800/8.0.0.00141T202311271501L`; conservative package updates, not a frozen GA install ([installed identities](infra/STATUS.md)) |
| Target | QNX 8.0.0, `QEMU_virt aarch64le`, QEMU/HVF on Apple silicon ([guest identity](infra/STATUS.md)) |
| Toolchain | `qcc -Vgcc_ntoaarch64le`, GCC 12.2.0; compiler package `12.2.0.01008T202610011452L` ([infra status](infra/STATUS.md)) |
| qnx-hvf | Pinned checkout `afdd0109847ec7af018ff1d711a466ab19f16110`; patched QEMU release `qemu-11.1.3-hvf`, emulator 11.1.3 ([notes and binary hash](infra/QNX_HVF_NOTES.md)) |
| Inference | Official QNX aarch64 `onnxruntime-1.24.4-r0` and matching dev package; exact URLs, hashes and dependency licences in [PACKAGES](models/qnx_ort/PACKAGES.md) |
| Neural artifacts | Aurchestra big/small `last.pt`, pinned code and weights revisions in [PROVENANCE](models/PROVENANCE.md); export and host environment in [model report](models/REPORT.md) |

## Host tools and licensed SDK

Use your own authorized myQNX account and SDP licence. Do not publish credentials, licence caches, SDK contents or generated QNX system images. The installer authenticates, accepts installer terms and activates deployed licences; account-specific requirements are in [QNX_INSTALL](infra/QNX_INSTALL.md).

The build scripts use the checkout location and `$HOME/qnx800`. Use a checkout path without spaces because guest Makefile recipes expand the project path directly. The recorded setup used macOS on Apple silicon.

Install the host prerequisites listed in [infra status](infra/STATUS.md), including Homebrew, Colima, Docker CLI and the QEMU-linked libraries. The recorded setup sequence, from the repo root, is in [QNX_INSTALL](infra/QNX_INSTALL.md):

```sh
infra/start_colima.sh
source infra/env.sh
docker build --platform linux/amd64 -t earshot-qnx-host:22.04 -f infra/Dockerfile infra
infra/install_sdp.sh /absolute/path/to/private-qnx-options
```

Create the private options file outside Git following [QNX_INSTALL](infra/QNX_INSTALL.md); no credential value belongs in this document. Installation selects baseline `com.qnx.qnx800` and adds mkqnximage, qemuvirt and virtio packages. The actual installed revisions and successful verification supersede the historical preparation sections of [STATUS](infra/STATUS.md).

The qnx-hvf checkout must be present at the pinned revision above; its source and release URLs are in [QNX_HVF_NOTES](infra/QNX_HVF_NOTES.md). Download/verify its prebuilt using the recorded invocation, then build the standard image while that profile is stopped ([notes](infra/QNX_HVF_NOTES.md)):

```sh
mkdir -p infra/vendor infra/state/ssh
git clone https://github.com/zzunkie/qnx-hvf.git infra/vendor/qnx-hvf
git -C infra/vendor/qnx-hvf checkout --detach afdd0109847ec7af018ff1d711a466ab19f16110
test -f infra/state/ssh/guest || ssh-keygen -t ed25519 -f infra/state/ssh/guest -N ''
QNX_HVF_HOME=$PWD/infra/qnx-hvf-runtime infra/vendor/qnx-hvf/bin/qnx-hvf qemu --download
source infra/env.sh
qnx-hvf doctor
qnx-hvf image "$PWD/infra/vm/a64"
```

The helper's actual image command is reproduced in [QNX_HVF_NOTES](infra/QNX_HVF_NOTES.md); it runs inside the licensed compiler container:

```sh
source /root/qnx800/qnxsdp-env.sh
cd /img
mkqnximage --type=qemu --arch=aarch64le --noprompt --ip=dhcp \
  --ssh-ident=/ssh_ident.pub --data-size=512 --build
```

It produces `output/ifs.bin` and `output/disk-qemu`. Supply your own dedicated SSH key pair as described in the notes and [env.sh](infra/env.sh), retaining the private key outside published files. The setup is a practical Rosetta arrangement, not an officially supported ARM Linux SDP host ([installation notes](infra/QNX_INSTALL.md)).

## Model export and official runtime

From `models/`, use the pinned upstream checkout and locked Python environment. These commands come from the [model report](models/REPORT.md), with output-directory preparation from [QUALITY_REPRODUCE.sh](models/QUALITY_REPRODUCE.sh); skip clone/environment creation for an already populated setup:

```sh
git clone --depth 1 https://github.com/ooshyun/fine_grained_soundscape_control.git upstream
git -C upstream fetch --depth 1 origin 135eaeb99834f92ff3afb6e58843f0f564ef2105
git -C upstream checkout --detach 135eaeb99834f92ff3afb6e58843f0f564ef2105
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv venv --python 3.11 .venv
UV_CACHE_DIR="$PWD/.uv-cache" ~/.local/bin/uv pip install --python .venv/bin/python -r requirements.lock.txt
mkdir -p logs out/quality out/demo downloads/quality
.venv/bin/python fetch.py
.venv/bin/python make_audio.py --prepare-only
.venv/bin/python export_onnx.py --models big small --checkpoint last
.venv/bin/python parity.py --models big small --checkpoint last --blocks 500
```

The small model's strict recurrent-state check fails; audio passes. Do not describe this command as an unconditional pass. The report retains both strict failures and the separately accepted long-stream audio evidence.

The export replaces complex FFT operations with real DFT matrices without changing neural weights. Prepare the source WAV before generating golden files: `make_audio.py --prepare-only` creates it. The recorded golden/runtime commands are in the [model report](models/REPORT.md) and [ORT README](models/qnx_ort/README.md):

```sh
.venv/bin/python generate_ref_vectors.py
python3 verify_refs.py
.venv/bin/python qnx_ort/fetch_prebuilt.py
python3 qnx_ort/generate_shapes.py
./qnx_ort/build_qnx.sh
```

The ORT build expects `models/qnx_ort/license-private` to contain a private writable copy of your own provisioned QNX licence cache, as documented in the [ORT README](models/qnx_ort/README.md). Its SDK mount is read-only. Never publish this cache. The downloader records hashes but does not claim package-signature validation. It fetches official binaries; a full ORT source build was not performed ([packages](models/qnx_ort/PACKAGES.md)).

## Image choice and boot

From the repository root, pick one guest profile. Use the secure development profile to reproduce the confinement tests. The standard image must already be built for its options and host keys. Never rebuild a mounted guest disk or run two guests against one disk.

The following command runs the secure image in the foreground using the original launcher configuration. Run it in a dedicated terminal from a stopped state. It uses the same loopback ports as the standard profile. The `--secure` shortcut mentioned in development notes is only available in checkouts with a profile-aware launcher.

```sh
source infra/env.sh
qnx/secure/build.sh
image="$PWD/infra/vm/a64-secure/output"
netdev='user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22'
for port in {7000..7010}; do netdev="$netdev,hostfwd=tcp:127.0.0.1:$port-:$port"; done
export QEMU_HVF_LATENCY_QOS=1 QEMU_HVF_WFI_SPIN_US=200
"$QNX_HVF_HOME/install/bin/qemu-system-aarch64" \
  -M virt,gic-version=3 -accel hvf,kernel-irqchip=off \
  -cpu host -smp 4 -m 2G -display none -no-reboot -serial mon:stdio \
  -kernel "$image/ifs.bin" \
  -drive "file=$image/disk-qemu,format=raw,if=none,id=drv0" \
  -device virtio-blk-device,drive=drv0 \
  -netdev "$netdev" -device virtio-net-device,netdev=net0 \
  -object rng-random,filename=/dev/urandom,id=rng0 \
  -device virtio-rng-device,rng=rng0
```

Alternatively, use `infra/boot_qnx.sh` for the standard profile only. The standard profile does not establish policy denials. The secure development image confines AI workers and leaves base services permissive. [Secure profile scope](qnx/SECURE_STATUS.md)

Before deploying, verify your own guest host key against the image or its console. The scripts use a dedicated known-hosts file. On the first connection, compare the fingerprint before accepting.

```sh
ssh -p 2222 -i infra/state/ssh/guest -o UserKnownHostsFile=infra/state/ssh/known_hosts root@127.0.0.1 uname -a
```

## Build the model bundle and application

On your own running guest, the full accepted model reproduction continues from `models/` ([model report](models/REPORT.md)):

```sh
.venv/bin/python long_reference.py
./qnx_ort/DEPLOY.sh
python3 qnx_ort/run_guest.py --phase bench
python3 qnx_ort/run_guest.py --phase stream
.venv/bin/python analyze_drift.py
python3 qnx_ort/prepare_production.py
./qnx_ort/DEPLOY.sh
python3 qnx_ort/run_guest.py --phase adapter
```

These are substantial inference checks; run them in an agreed quiet window, separate from other scorers. `prepare_production.py` consumes saved timing/drift results and writes the model/runtime `production.tar`; its prerequisites are real measured artifacts, not fabricated metadata. The standalone deploy stages only under `/tmp/models/ort`. The application deploy below installs the bundle persistently under `/data/earshot`.

From the repo root, the host core build uses [core/Makefile](core/Makefile), and the real application commands match [qnx/REPORT](qnx/REPORT.md):

```sh
make -C core all
make -C core unit
make -C qnx qnx PIPELINE=real SAFETY=real AI=ort
make -C qnx deploy PIPELINE=real SAFETY=real AI=ort
```

The QNX makefile recompiles the core for the guest; the host archive is not linked into QNX. Its `-fno-tree-vectorize` workaround applies to core objects because GCC hit an internal compiler error in `pipeline.c` ([QNX build notes](qnx/BUILD.md), [guest makefile](qnx/Makefile.guest)). Deploy stops/replaces only Earshot services, copies phone HTML and the model bundle, and runs `/data/earshot/start.sh`; it does not reboot. **Explicit real flags are essential:** makefile defaults select stubs ([qnx/Makefile](qnx/Makefile)).

## Scenes, bridge and phone UI

The scene generator needs LibriSpeech, CIPIC HRIR files and the Freesound manifest/assets at the paths in [world/ASSETS](world/ASSETS.md) and [sources.py](world/sources.py). These source URLs/notices are recorded, but there is no complete world asset/environment bootstrap script: clean-checkout provisioning is **TBD**. The recorded world environment is described in [world/REPORT](world/REPORT.md); bridge package pins are [bridge/requirements.txt](bridge/requirements.txt). Do not treat the existing private virtual environment as a distributable dependency bundle.

With that environment/assets present, generate scenes from `world/` using the report's command ([world report](world/REPORT.md)):

```sh
.venv/bin/python scenes.py --demo --eval-count 200 --seed 42 --target-speech-dbfs -21.0
```

From `qnx/`, capture without playback or use the recorded live demo command ([QNX build notes](qnx/BUILD.md)):

```sh
../world/.venv/bin/python ../bridge/earshot_world.py --scene talk_with_friend --seconds 60 --no-play --capture ../bridge/out/manual
make demo SCENE=talk_with_friend
```

The second command plays through the Mac's selected CoreAudio device. The phone HTML is served by the real guest controller at `http://127.0.0.1:7001` on the Mac ([runtime report](qnx/REPORT.md)). This loopback address is not a phone network route; remote physical-phone access is **TBD**. The [phone report](phone/REPORT.md) documents a separate mock server; mock events are not QNX evidence. Empathy controls currently store mode only; live bridge MSBG processing is absent ([runtime report](qnx/REPORT.md)).

From `qnx/`, `make trace-pull` retrieves application traces and `make stop` stops Earshot services ([makefile](qnx/Makefile)). Shipping hearing outcomes are now recorded in [summary.json](docs/evidence/summary.json), [scores.csv](docs/evidence/scores.csv) and the [QNX outputs report](hearing/REPORT.md#qnx-outputs), using the eligible capture index described in [HASPI_CAPTURE_REPORT](qnx/HASPI_CAPTURE_REPORT.md). See [README](README.md) for results and limitations; the earlier hearing smoke test is not a final result.

There is no demonstrated root `make setup/demo/gate` or complete gate pass count; see [LIMITS](LIMITS.md). Fresh-machine end-to-end reproduction remains **TBD**. The short kitchen check was exercised on the existing guest. A fresh SDK-to-guest installation was not repeated.
