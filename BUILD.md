# Build and check Earshot

You can listen, verify a real worker death and replay the measurements without an SDK. To change the processing or collect new audio you need a licensed QNX 8 installation. Run the commands from the repository root unless a step says otherwise.

## Listen without a guest

* Open [the pocket demo](site/offline.html) in a recent browser. It is one self-contained file with the audio embedded. Start at low volume. It never asks for a microphone.
* In **Explore**, search for **Find one voice**. [The table](site/table.html) works with the example, a mono file or an optional two to six second recording. It can run on one laptop. Run `world/.venv/bin/python web/table_copy.py out/Earshot-table.html` to make a portable copy after setup. That file includes all 54 views and cannot connect to a guest.
* To [mix 20 estimated sounds](docs/STUDIO.md), open Studio. Try **Speech + birds**. **Save an editable copy** produces an offline mixer with all 20 estimates and the original stereo sound. The page needs no OS image. To separate a personal clip, supply the matching checkpoint or let the public page request it. Audio remains in the tab on this route.
* Select **Phone** in the gallery to [step through the controller](site/taps.html). This recording needs no guest, LAN or phone. Build a portable copy with `world/.venv/bin/python web/phone_copy.py out/Earshot-phone.html`. Use a fresh output path. Run `world/.venv/bin/python web/controller.py` to check the two stereo files, every screenshot and all 6,500 block decisions.
* [One listen](site/session.html) is a second self-contained page. You can use it without a server. It contains 96 clips plus a practice sample. Use one of the four forms and read the [scoring and privacy notes](docs/LISTENING_SESSION.md) before sharing any results.
* To hear all the recordings, run `python3 -I -S bridge/gallery.py` with Python 3.9 or newer. On a Mac, `./Listen.command --recordings` does the same. The [launcher](bridge/gallery.py) uses only the standard library and binds to loopback. Press Control-C in its terminal to close it. All packaged recordings play offline. Separating your own recording in a browser also requires model weights. Choose the matching local file or download the model when prompted.
* For local QNX controls and audio processing, install [uv](https://docs.astral.sh/uv/) and use the following commands. Without the dependencies, double-clicking [Listen.command](Listen.command) opens the recorded version.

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
| `world/.venv/bin/python world/recordings/report.py --check` | Replays [the 288-clip test](world/recordings/README.md) from the public decision logs. No guest or downloads required. |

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

For [optional word lookup](captions/RESULTS.md), use `make lookup-build` with the licensed build environment. This fetches the pinned whisper.cpp sources and 77.7 MB tiny.en model, checks both and builds a temporary-process helper. Reopen the listening room. On the ordinary development guest, disconnect the phone, play a scene for a few seconds and choose **Last phrase**. Consent is required before sending both clips for recognition. The test appliance and online recordings offer no personal recognition.

With a built-in 30-second scene, pause or restart the speech worker, then use **Stop and inspect this take**. The [offline replay](docs/LAST_TAKE.md) contains both sides of the audio connection and the guest’s choices for up to eight seconds. It works with either speech engine. Personal audio is excluded from this feature.

* While playing a scene or file, switch between **QNX return** and **Original room**. The reference plays at half amplitude. The [browser](site/listen/ab.js) delays it by 174 samples to match the nominal fitted path and crossfades for 12 ms before the playback queue. An override or a different fitting mode can have a different delay. The switch follows any queued audio. It never changes the mix, the peak meters, the saved tracks or a microphone session.
* To reuse settings, open [Studio](site/studio.html) from the local listening room and choose a mix. Follow the link to the live page and stop playback. Review the 21 levels and apply them explicitly. The page checks the guest readback and offers undo. Your hearing profile stays separate. The optional Arm session has only two speech controls.
* In [Live.command](Live.command), stop a built-in scene, turn off **Face forward** and select **Use your phone**. [Match the four digits](docs/PHONE.md) before approving the phone. The link lasts up to ten minutes on trusted private Wi-Fi. Audio playback stays on the Mac.
* `make phone` opens an optional QR relay on a private IPv4 address. Use a trusted LAN. The link grants control of the mix and fault buttons over unencrypted HTTP. Control-C closes it. The controller originates on the guest at [localhost port 7001](http://127.0.0.1:7001/).
* `make compare SCENE=cafe TAKE=1` plays a short, recorded hearing simulation from the 30 included takes. The phone can switch between the recorded conditions. For the six 30-second comparisons run `make empathy` first. It uses existing verified recordings or captures the missing scenes and calibration on the idle development guest, with no playback. `make compare-long` plays through the Mac's selected sound output.
* [Room.command](Room.command) asks before recording 12 seconds of microphone and QNX return audio to `bridge/out/room-*`. It does no playback during recording. A single microphone supplies no stereo direction information. Use only recordings you have permission to process.
* [Use a phone to check the return](docs/LOOP.md). Start the dedicated Mac marker mode from the live page. It gates the microphone around at most six short sounds. Keep the ordinary microphone off during this test. The live page can also estimate delay from a separately recorded marker test. [The analyzer](bridge/loop_delay.py) can also read recordings with `--speaker FILE.wav --earbud FILE.wav`. Each needs both direct and returned chirps. Its `--self-test` uses synthetic echoes. No acoustic or Bluetooth result is inferred from a network timestamp.
* Interactive low-delay mode temporarily changes the dedicated guest's TCP delayed acknowledgement timer from 40 ms to 1 ms, then checks restoration on exit. [Transport guard](qnx/low_delay.py). It affects the entire guest while active.

## Recover the current sentence

To compare all 42 pairs, open [the return to speech](site/return.html) through the recorded gallery. The page requests the needed sections of the published archives and checks both the compressed and the recovered bytes. Use a recent browser with raw DEFLATE support. A host without byte ranges will need a larger download. `make recovery-check` uses Clang and the project Python environment to check the memory protocol and [published study](recovery/RESULTS.md) independently.

To rerun the [experiment](recovery/PROTOCOL.md), prepare the Arm trial below and the ordinary QNX build. Use `make recovery-build`, then `make recovery-pilot`. Verify the printed output directory with `world/.venv/bin/python recovery/evidence.py --pilot DIRECTORY`. Run `world/.venv/bin/python recovery/capture.py paired` with the appliance ports free, then `world/.venv/bin/python recovery/evidence.py --inspect DIRECTORY`. Each boot works on an isolated copy of the appliance and uses only the included voice material. Keep the machine awake and otherwise idle. The test never installs this recovery mode into Live or Arm.

## Arm trial

On the provisioned Apple Silicon Mac, you can try the [one-core speech engine](models/c_infer/accelerate/RESULTS.md) using **Arm.command**. The ordinary [Live.command](Live.command) continues to use ONNX Runtime.

1. Use a developer checkout with the licensed SDK, the recorded application, matching stopped appliance and pinned guest identity. Run `make arm-build` once after the standard build to export the two checkpoints and compile the optional workers. The trial refuses an unknown binary, disk image or busy port. The public source archive excludes all QNX images and keys.
2. Run `make arm-demo` or open [Arm.command](Arm.command). A private copy boots on loopback ports 2233, 7100 and 7101. The [launcher](models/c_infer/accelerate/session.py) verifies the installed files and restricted worker identities. It changes only that temporary disk. The local listening room displays **Arm speech engine** when ready. Playback is initially off.
3. Start a scene at low volume. Adjust speech and background, choose a preset or pause and restart the main worker. The optional 20-channel estimates still use ONNX Runtime. This guest supports the ordinary stereo input, including AMI excerpts and local recordings. Direction and speaker matching need the separate development helpers in the regular app.
4. Choose **End trial** or press Control-C in its terminal. Closing the tab alone stops playback and leaves the temporary guest available until the terminal process exits. To check the launch and shutdown with muted Chrome, install the [browser test dependencies](tests/package-lock.json) with `npm ci --prefix tests`, then run `make arm-test` with the appliance stopped. It uses the mixed conversation and AMI files.
5. Optional speech catch-up: run `make catchup-build` once, then `make catchup-demo` (or `./Arm.command --catch-up`). Both speech workers then replay up to four skipped inputs instead of resetting, as measured in the [short-gap study](recovery/gaps/PROTOCOL.md) (median +4.1 dB on all 12 readers, [data](docs/evidence/field/gaps/summary.json)). The launcher refuses any worker other than the measured `qnx/build/gaps/fill`. `make catchup-natural` repeats the [four-boot comparison without injected gaps](recovery/gaps/NATURAL.md).

## Repeat the experiments

Keep the guests idle between tests. Use a separate checkout for experiments that replace reports. Do not publish `infra/state`, `infra/vm`, licence material, generated model bundles, private audio, the entire working directory or a staged qualification directory.

| Command | Work and side effects |
| --- | --- |
| `make test` | Host contracts, fault controls, timing joins, model evidence, fitting and the listening room. Needs the prepared environments, a recent Node.js and Clang. Refreshes the warning fixture. |
| `make guest-test` | Muted checks on the idle development guest. Exercises controls, audio, pauses and process recovery. Each run writes a new report in `bridge/out/guest-contract` and preserves the published recording. |
| `make browser-test` or `make browser-guest` | Installs the locked Playwright client and runs muted Chrome checks. The second also uses guest audio and deliberate faults. Install Chrome first. Reports stay in `bridge/out/browser`. |
| `make browser-studio` | Regenerate the browser’s five-output map, compile the SIMD worker, rebuild the offline mixer template and check sample integrity and state reset. Requires the UW large five-output checkpoint, [Zig and the model environment](web/README.md). |
| `python3 web/remix/build.py --build` | Refresh the offline player used by Studio. Run with `--check` to compare it against the shared fader and rendering code. |
| `make trace` | Captures a new real model kill, QNX kernel sample and audio in a private directory. See [the codelab](docs/CODELAB.md). |
| `make word WORD=tempest` | Aim one real restart at [your choice of eight words](docs/WORDS.md). Opens the local recording after verification. No microphone or automatic playback. Requires the compiler VM to decode the trace. |
| `make accessibility` | Runs axe-core checks with muted Chrome and a simulated controller. Review the flags that still need a person. |
| `make engines` | Installs Playwright’s WebKit and Firefox inside `out/testing-browsers` and checks listening tasks with their audio outputs muted. |
| `make gate` | Runs the host suite and scores available evidence against the 18 original targets. A miss returns nonzero. It refreshes the scorecard, measurements and pocket demo. |
| `make qualify` | Starts a fresh build and measures all 18 targets independently. See the next section. |
| `make timing` | Restarts development services and records [a separate paced 105,000-block trace](docs/evidence/field/STREAM.md). |
| Optional Arm speech engine | [Build both variants](models/c_infer/accelerate/PROTOCOL.md#reproduction) to repeat the isolated and crossover tests on disposable disk copies. The [results](models/c_infer/accelerate/RESULTS.md) are separate from the default build. |
| `make benchmark`, `make restart`, `make load` | Independent model speed, process restart and contention tests. Load temporarily raises the guest network stack priority and includes an intentionally demoted output control. |
| `make studio` | Runs the offline guest separator on 30 mixtures and compares every signed sample to the published stems in a fresh output folder. |
| `make conversation-study` | Uses a separate evaluation checkout. Builds the two-stage helper and compares [170 rooms and 180 direction trials](direction/CONVERSATION.md). Preserve first captures and interrupted attempts. |
| `make passing-study` | Keep the raw captures from the conversation study and run [57 paired comparisons](direction/WITHOUT_SIREN.md). This also checks every selected waveform against its original QNX log and recomputes [all combinations of the remaining sources](direction/OPENINGS.md) in each room that still triggered a warning. |
| `make readers-check` | Recheck the [audiobook study](world/recordings/readers/PROTOCOL.md) and replay the selected readings in WebAssembly. `make readers-study` uses both original LibriSpeech splits and the QNX mute probe from `bash world/recordings/build.sh guest` in a separate checkout. |
| `make lookup-check` | Check [word results](captions/RESULTS.md) from the token archive, release decision, recording digests and mono previews. `make lookup-study` needs a separate checkout with the full conversation captures. |
| `make kitchen-check` | Reconstruct the [six-second kitchen mixes](web/kitchen/PROTOCOL.md), decision logs and scores from the public examples and the separate comparison archive. |
| `make kitchen-study` | Rebuild the input rooms first. Run in a separate checkout without existing kitchen results, with Chrome, `npm ci --prefix tests` and the standard idle guest. The recorder sends 36 mixes over the local browser link and requests 21 main-worker restarts. |
| `make meters`, `make faders` | Use a separate evaluation checkout without prior measurement files. The first evaluates suggested labels. The second records 20 controls at three positions on 100 new mixtures and renders the six phone presets in two rooms. [Test plan](docs/FADERS.md) |
| `make meeting` | Fetches the credited AMI excerpts, runs the table microphone pair through QNX and rebuilds the recorded meeting controls. [Input ranges](docs/evidence/field/meeting_inputs.json) |
| `make front-study`, `make follow-study` | Rebuilds [directional](direction/PROTOCOL.md) and [speaker selection](direction/TURNS.md) evidence and examples. Use the recorded models and seeds in a separate evaluation checkout. |
| `make table-check` | Reconstructs all 54 directional views with Node and independently verifies inputs, estimates, time logs and scores in Python. |
| `make table-study` | Uses a running development guest and the [fixed table inputs](site/listen/table/inputs.json). Writes a new local study to `direction/out/table-study` and verifies it. The public results stay intact. |
| `make sound` | Runs the [VirtIO audio experiment](qnx/audio/README.md) with the dedicated test appliance. |
| `make endurance` | One local million-block repetition with an existing matching appliance. An existing local run is preserved. |

### Fresh qualification

After provisioning, run `make qualify`. Allow several hours, an uninterrupted power supply, a network connection for tool and asset downloads, and space for separate environments, disks and recordings. The [staging code](qnx/qualify.py) uses an allowlist of source inputs. It includes the frozen alarm test plan and **zero published results**. It links private local SDK resources and SSH identities only inside the ignored `out/recheck-*` tree.

The [qualification sequence](qnx/qualification.sh) creates its own secured development disk and autostart appliance. It reserves development ports 12222 and 17000–17010 and the appliance ports 2233, 7100 and 7101. It can coexist with the ordinary development guest, although concurrent work can skew timing. The last recording alone takes about 100 minutes. Check the directory printed at exit for `docs/evidence/field/local/gate.jsonl`. The [probe for the recheck](infra/STATUS.md) uses the controller’s native HTTP authority and the recheck’s separate socket. A failed service check stops the run before the long model comparisons. A finished audit can still return failure when a target is missed. A setup or recording error is a different outcome and leaves the directory for inspection. The script verifies the owned PID and disk before stopping its guests.

For repeat runs, `make qualify-cached` can reuse [120 original downloads](qnx/pinned_downloads.py) with pinned SHA-256 digests. This covers public checkpoints, data archives, 90 QNX repository packages, acoustic filters and 12 ambience previews. Each file is copied independently and verified before use. A changed input stops the run. Missing files use the ordinary download path. Test the copy step without starting QNX with `python3 qnx/qualify.py --cached-inputs`. The staged `downloads.json` names every reused input. Upstream code, Python installations and other tools can still need network access. All exports, guest programs, scenes, test inputs derived from the original files and measurements are rebuilt.

Before either build boots, [the input check](world/recipes.py) verifies every one of the 1,524 waveforms against the 206 published room recipes. A different decoder, trimming rule or source is grounds to stop. To test just that step from scratch after setup, run `world/.venv/bin/python tests/room_inputs.py --regenerate`. It uses a temporary directory. See [the failed attempts and paired comparison](docs/evidence/field/windows/README.md) for why only the offline hearing tests use ten packets in flight.

The six-second and thirty-second hearing comparisons use ten packets of prerecorded input at a time. The historical captures had four. [Both sets of clocks](docs/evidence/field/windows/README.md) show what happens when a source runs dry. The scorer verifies the declared packet count, metadata, original recordings and every guest trace. It rejects mixed settings or a midstream hold in the accepted audio.

The [first complete rebuild](docs/evidence/recheck/README.md) matched the executable files and the audio inputs. It passed 14 of 18 checks. To verify this result without another boot, run `world/.venv/bin/python tests/recheck.py --check` after setup. This also replays the four queue settings. Run `world/.venv/bin/python tests/held_input.py` for the preceding interrupted capture.

For quick review use `make audit` in the original checkout. It reads the published results without running the fault generator or changing the selected trial.
