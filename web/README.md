# A listening test that runs in a browser

The [mute test](../site/guard.html) and [studio](../site/studio.html) use the same detector, fitting, mixer, override and limiter source as the guest. Neither page runs QNX in a tab. In the studio the recorded estimates come from a separate, offline QNX run. In the mute test a timely silent estimate prevents a missing model from selecting the raw room automatically. Both paths warm the faders on silence and keep the 64-sample stereo delay. Input is 16 kHz, two interleaved float channels, 96 frames per block.

## Run or rebuild

Serve the site from its root with `./Listen.command` or use the hosted copy. Playback requires an explicit action. `file://` cannot load the worker. Opening the test downloads the engine and an original stereo music bed. Warnings and decoys are calculated from oscillators at the requested level. A local recording replaces the music and generated cue entirely. The worker has no access to the microphone. It posts only in-memory results to its own page.

The repository includes a standalone WebAssembly reactor with zero imports. Rebuild from the repository root with Zig 0.14.1, Node, Clang and the world Python environment.

```sh
# Optional user-local compiler installation
uv venv --python 3.12 web/.venv
uv pip install --python web/.venv/bin/python ziglang==0.14.1
export ZIG="$(web/.venv/bin/python -c 'import pathlib,ziglang;print(pathlib.Path(ziglang.__file__).with_name("zig"))')"
make wasm
```

`make portable` compares the existing module with a fresh native build and the independent native alarm harness. It checks every class, limiter reading and audio sample across left and right examples, quiet cues, music, the door chime, horn enabled and disabled, silence, full-scale inputs, three fitting profiles and bypass. Test tolerances are absolute sample error below 0.00001, gain reduction error below 0.001 dB and zero class mismatches. This is a numerical regression test. It gives no guarantee about unseen warnings, timing on hardware or accuracy for a listener.

The [licenses](licenses) cover compiler support and library components from Zig and WASI libc. The music is generated in [fixtures.py](fixtures.py) with the project's [synthesizer](../world/synth.py). The chime, dual-tone examples and noise levels are demonstrations outside the frozen evaluation set.

## Separate an unseen recording

[Speech mixer](../site/focus.html) accepts a local file or a built-in example. Choose **Separate speech** to start. The page delivers the recording to a dedicated worker only after the model and DSP have loaded. No microphone permission, login or audio upload is required. Cancelling terminates the worker and clears derived downloads. Erasing also releases the original. Anything downloaded separately stays on the device.

On the hosted site a GET retrieves one approximately 10 MB checkpoint from [the original publisher](https://huggingface.co/ooshyun/fine_grained_soundscape_control/tree/5197565959392e3a56376908cfb4a984c0f7c768). That request exposes ordinary network metadata such as the IP address to the model host. Alternatively choose a local copy of the corresponding `last.pt`. A prepared Earshot listening room on loopback supplies its own two checkpoints. The model host never receives a filename or recording. The repository contains no trained parameters.

[The layout generator](voice_layout.py) maps the uncompressed numeric storage of the two pinned files into [the C engine](../models/c_infer/earshot.c). It saves names, shapes, offsets, matrix-transpose instructions and common Fourier constants. The browser checks the complete source SHA-256 before assembly and the entire resulting C weight buffer afterward. It never reads or executes pickle instructions. The WebAssembly module has no imports.

[The browser runner](voice.c) uses the same 16 kHz format, interleaved stereo, gain rule and 64-sample frame alignment as the QNX AI. Each run starts afresh. Four frequency bins share matrix loads and independent LSTM state. Vector exp uses split log(2) range reduction and a degree-seven polynomial. QNX continues to use its own ONNX Runtime. Check the numerical effect with the tests below. A sample of near-silence can have low relative SNR even when absolute errors are tiny. The first 360 ms are reported separately.

The speech estimate combines all speakers. The background is the input minus that mono estimate. Both processed choices retain the detector and ceiling, so either can switch to the original room. The WAV compensates for the nominal 64-sample delay plus a 110-sample group delay with fitting. The warning bypass can be earlier. Display and export distinguish playback attenuation from digital mix levels. The busy-phrase button maximizes estimated residual-to-speech energy in a two-second window, in 100 ms steps, with speech energy at least 20% of the loudest such window. Both inferred sources must exceed −60 dBFS RMS. This heuristic is for navigation.

After preparing the model and reference files as described in [the build guide](../BUILD.md), rebuild with the Zig path above.

```sh
models/.venv/bin/python models/c_infer/export_weights.py
make browser-ai
```

The test rejects altered model bytes and layout descriptors. It runs all 2,000 reference steps against the continuous PyTorch path, tests state reset and checks restored gain and alignment. If a current guest parity capture exists it compares that output, too. The small offline rendering tests also exercise the last sample, stereo polarity, all three FIR delays, gain matching, full mute and the warning override. Browser speed varies with device and browser. No browser timing enters the QNX audit.

### Picking the browser implementation

We [compared two builds](voice_speed/PROTOCOL.md) using the same local models and four recordings. The candidate ordered weights into tiles for SIMD and needed 768 KiB more memory per worker. All samples matched across paired builds in all 48 worker runs, including WebKit and Firefox. Chrome finished sooner on the candidate in eight out of eight pairs. The median reductions were **4.33%** on the small network and **3.10%** on the large network. Both missed the 5% minimum we set beforehand. The page still loads the original 31,906-byte module.

[Inspect the recorded pairs](../docs/evidence/field/voice_speed.json) or run `world/.venv/bin/python web/voice_speed/report.py --check`. These are offline processing times on one Mac. The [QNX Arm trial](../models/c_infer/accelerate/RESULTS.md) used different kernels and measured time per streaming block.
