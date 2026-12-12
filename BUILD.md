# Build and check Earshot

You can listen, verify a real worker death and replay the measurements without an SDK. To change the processing or collect new audio you need a licensed QNX 8 installation. Run the commands from the repository root unless a step says otherwise.

## Listen without a guest

* Open [the pocket demo](site/offline.html) in a recent browser. It is one self-contained file with the audio embedded. Start at low volume. It never asks for a microphone.
* For the full listening room, install [uv](https://docs.astral.sh/uv/) and use the following commands. The server binds only to loopback. Press Control-C in its terminal to close it.

```sh
uv venv --python 3.11 bridge/.venv
uv pip install --python bridge/.venv/bin/python -r bridge/requirements.txt
./Listen.command
```

A file picker in a public demonstration uses the browser. Pages marked **Local QNX** need the application below. Requests to a developer's guest stay on that developer's Mac. The [phone controller](#phone-and-audio) is a separate, deliberate network action.

## Verify the public evidence

| Command | What it verifies |
| --- | --- |
| `make lesson` | Rejoins output, kernel evidence and the stereo waveform across a real kill and a pause. Python 3.9 or newer. [Read the lesson](docs/CODELAB.md). |
| `make audit` | Recomputes published results and checks the site, media and evidence. Needs Node.js and uv. The first invocation can fetch Python 3.11, NumPy and SoundFile. |
| `python3 qnx/qualify.py` | Stages the source inputs in a temporary directory, checks the shell script and discards the staging directory. No guest starts. |
| `make offline` | Rebuilds the single-file demonstration in a prepared checkout. |

A passing audit means the numbers in [the scorecard](docs/evidence/field/RESULTS.md) can be derived from the published data. It preserves failed targets. [The evidence index](docs/evidence/README.md) points to individual records.

## Build on Apple Silicon

### Recorded environment

| Component | Recorded build |
| --- | --- |
| Host | M4 MacBook Air on macOS 26.2. Colima with Rosetta runs the Linux x86-64 compiler container built from Ubuntu 22.04. |
| Guest | QNX 8.0.0 on QEMU virt, little-endian AArch64, four vCPUs, 2 GiB, Apple HVF. |
| Toolchain | SDP 8.0 with conservative updates, `qcc -Vgcc_ntoaarch64le`, GCC 12.2.0. [All 238 package versions](infra/sdp8-packages.txt). |
| Emulator | qnx-hvf revision `afdd0109847ec7af018ff1d711a466ab19f16110`, QEMU 11.1.3. [Source, checksums and image options](infra/QNX_HVF_NOTES.md). |
| Runtime | Official QNX aarch64 ONNX Runtime 1.24.4-r0. [Pinned runtime files](models/qnx_ort/PACKAGES.md). |
| Models and scenes | [Aurchestra, WeSpeaker and other model inputs](models/PROVENANCE.md), [audio assets](ASSETS.md) and [scene recipes](docs/evidence/field/scenes.csv). |

### Once per licensed host

Use a short path without spaces, for example `~/Earshot`. Use an Apple Silicon shell with Xcode command line tools, Homebrew, Rosetta for the Colima VM and the usual macOS SSH tools. The guest uses loopback ports listed in [the host table](infra/STATUS.md). Keep the project on a trusted machine.

```sh
brew install colima docker glib pixman libslirp uv ffmpeg node
bash infra/start_colima.sh
source infra/env.sh
docker build --platform linux/amd64 -t earshot-qnx-host:22.04 -f infra/Dockerfile infra
```

The compiler image excludes the SDK and private state. The [licensed installation guide](infra/QNX_INSTALL.md) explains how to supply the Linux SDK at `~/qnx800` and your licence cache at `infra/state/license`. **Review that step before running an installer.** The optional installer signs in, accepts vendor terms and activates all deployed licences. Skip it if those files are already present. The application setup never signs in or activates licences.

### Build and start the application

```sh
make setup
make doctor
make demo
```

1. [Setup](qnx/prepare.sh) checks the compiler image. [The host preparation](infra/foundation.py) retrieves the pinned qnx-hvf source and emulator if missing, creates a dedicated local Ed25519 key pair, then builds the base `a64` image if needed. It derives the SSH host pin from the generated local image before connecting. It refuses an incomplete key pair or a changed identity. Do not delete a pin just to get past a mismatch. Verify which disk and keys belong together.
2. Setup creates Python 3.11 environments under `world`, `models` and `hearing`, obtains the model inputs and runtime libraries, exports four ONNX models and prepares scenes. Downloads and conversions can take time. [Asset provenance](ASSETS.md) includes the original and generated material.
3. The [secure image script](qnx/secure/build.sh) builds a separate disk with a worker security policy. The [launcher](qnx/cold_boot.py) starts or checks this development guest. QNX hosts the controller and audio processes. The main and backup models run under [QPLMS](qnx/workers.plms). The first deployment installs the models, libraries, programs and phone page under `/data/earshot`.
4. `make doctor` checks host prerequisites, the pinned emulator, SSH identities and the existing local host pin without booting or contacting a VM. It does not test licence validity. `make demo` opens a local browser session. Start with the built-in recording. Playback and microphone use require explicit actions.

Setup keeps running services if the development controller already responds. After a source change use `make build` and then `make deploy` with the dedicated development guest idle. Deployment replaces the application and restarts its services. `make -C qnx stop` stops those services. The guest stays running. Do not rebuild a mounted disk or run two processes against one disk. The dedicated Colima context is `colima-earshot`. Stop it with `colima stop earshot` when its builds and containers are finished.

### Silent check

```sh
world/.venv/bin/python bridge/earshot_world.py \\
  --wav site/listen/kitchen.wav --seconds 6 --no-play \\
  --capture "bridge/out/kitchen-$(date +%Y%m%d-%H%M%S)"
```

Read the resulting `summary.json`. Expect 1,000 returned blocks, zero sequence errors, the real pipeline and ONNX Runtime. [Protocol and sample layout](qnx/PROTOCOL.md). This checks the software path, with no physical playback.

## Phone and audio

* `make phone` opens an optional QR relay on a private IPv4 address. Use a trusted LAN. The link grants control of the mix and fault buttons over unencrypted HTTP. Control-C closes it. The controller originates on the guest at [localhost port 7001](http://127.0.0.1:7001/).
* `make compare SCENE=cafe TAKE=1` plays a short, recorded hearing simulation from the 30 included takes. The phone can switch between the recorded conditions. For the six 30-second comparisons run `make empathy` first. It uses existing verified recordings or captures the missing scenes and calibration on the idle development guest, with no playback. `make compare-long` plays through the Mac's selected sound output.
* [Room.command](Room.command) asks before recording 12 seconds of microphone and QNX return audio to `bridge/out/room-*`. It does no playback during recording. A single microphone supplies no stereo direction information. Use only recordings you have permission to process.
* The live page can estimate delay from a separately recorded marker test. [The analyzer](bridge/loop_delay.py) can also read recordings with `--speaker FILE.wav --earbud FILE.wav`. Each needs both direct and returned chirps. Its `--self-test` uses synthetic echoes. No acoustic or Bluetooth result is inferred from a network timestamp.
* Interactive low-delay mode temporarily changes the dedicated guest's TCP delayed acknowledgement timer from 40 ms to 1 ms, then checks restoration on exit. [Transport guard](qnx/low_delay.py). It affects the entire guest while active.

## Repeat the experiments

Keep the guests idle between tests. Use a separate checkout for experiments that replace reports. Do not publish `infra/state`, `infra/vm`, licence material, generated model bundles, private audio, the entire working directory or a staged qualification directory.

| Command | Work and side effects |
| --- | --- |
| `make test` | Host contracts, fault controls, timing joins, model evidence, fitting and the listening room. Needs the prepared environments, a recent Node.js and Clang. Refreshes the warning fixture. |
| `make guest-test` | Muted checks on the idle development guest. Exercises controls, audio, pauses and process recovery. |
| `make browser-test` or `make browser-guest` | Installs the locked Playwright client and runs muted Chrome checks. The second also uses guest audio and deliberate faults. Install Chrome first. Reports stay in `bridge/out/browser`. |
| `make trace` | Captures a new real model kill, QNX kernel sample and audio in a private directory. See [the codelab](docs/CODELAB.md). |
| `make gate` | Runs the host suite and scores available evidence against the 18 original targets. A miss returns nonzero. It refreshes the scorecard, measurements and pocket demo. |
| `make qualify` | Starts a fresh build and measures all 18 targets independently. See the next section. |
| `make timing` | Restarts development services and records [a separate paced 105,000-block trace](docs/evidence/field/STREAM.md). |
| `make benchmark`, `make restart`, `make load` | Independent model speed, process restart and contention tests. Load temporarily raises the guest network stack priority and includes an intentionally demoted output control. |
| `make studio` | Runs the offline guest separator on 30 mixtures and compares every signed sample to the published stems in a fresh output folder. |
| `make front-study`, `make follow-study` | Rebuilds [directional](direction/PROTOCOL.md) and [speaker selection](direction/TURNS.md) evidence and examples. Use the recorded models and seeds in a separate evaluation checkout. |
| `make sound` | Runs the [VirtIO audio experiment](qnx/audio/README.md) with the dedicated test appliance. |
| `make endurance` | One local million-block repetition with an existing matching appliance. An existing local run is preserved. |

### Fresh qualification

After provisioning, run `make qualify`. Allow several hours, an uninterrupted power supply, a network connection for tool and asset downloads, and space for separate environments, disks and recordings. The [staging code](qnx/qualify.py) uses an allowlist of source inputs. It includes the frozen alarm test plan and **zero published results**. It links private local SDK resources and SSH identities only inside the ignored `out/recheck-*` tree.

The [qualification sequence](qnx/qualification.sh) creates its own secured development disk and autostart appliance. It reserves development ports 12222 and 17000–17010 and the appliance ports 2233, 7100 and 7101. It can coexist with the ordinary development guest, although concurrent work can skew timing. The last recording alone takes about 100 minutes. Check the directory printed at exit for `docs/evidence/field/gate.jsonl`. A finished audit can still return failure when a target is missed. A setup or recording error is a different outcome and leaves the directory for inspection. The script verifies the owned PID and disk before stopping its guests.

For quick review use `make audit` in the original checkout. It reads the published results without running the fault generator or changing the selected trial.
