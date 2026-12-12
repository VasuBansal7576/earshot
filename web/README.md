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
