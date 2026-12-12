# Which sounds survived mute?

[Try the passing ambulance](../../site/recordings.html?clip=378257) · [All 864 trials](../../docs/evidence/field/recordings.csv) · [Test design](PROTOCOL.md) · [Recording credits](clips.json)

Play the original quietly. During playback switch to **All sliders muted**. For 11.28 seconds the [passing ambulance](https://freesound.org/s/378257/) produces no output at all. In contrast, the [wail](../../site/recordings.html?clip=58014) opens the original stereo sound for much of its duration.

The detector looks at the original input every six milliseconds, even when every fader is at minimum. Any response can restore stereo input. A particular sound label needs stronger evidence. A response near the end of a sound can make a good count while losing most of the sound itself.

## Seven groups

This experiment includes every CC0 file from seven selected FSD50K evaluation labels. Each file contributes once to a group, including files too short for the rule to decide. **Open** counts files with at least one open block. **Level** counts files whose output RMS reached the input RMS over the entire clip. These counts apply at a common peak of −12.04 dBFS. The two columns on the right repeat the opening count at a lower level or with the optional horn rule enabled.

| File label | Files | Open | Siren response | Level | Open at −30.10 dBFS | Open with horn on |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Siren | 34 | 24 | 20 | 16 | 24 | 24 |
| Vehicle horn | 31 | 15 | 3 | 8 | 16 | 15 |
| Doorbell | 17 | 8 | 0 | 6 | 8 | 8 |
| Bicycle bell | 30 | 6 | 0 | 4 | 6 | 6 |
| Microwave oven | 40 | 6 | 0 | 1 | 6 | 6 |
| Dishes and pans | 82 | 9 | 0 | 4 | 9 | 10 |
| Road traffic | 54 | 3 | 0 | 0 | 3 | 3 |
| All | 288 | 71 | 23 | 39 | 72 | 72 |

**The optional horn rule gave a horn response on zero of 31 vehicle horn files.** It marked two dishes and pans clips as horns. Other responses opened the room on 15 vehicle horn files. The setting stays off by default.

The labels cover whole files. A clip can contain multiple events, sound effects, speech, pauses or music. The source cannot tell us whether the target was playing at the exact instant of a response. An open block can even coincide with silence. These results describe the selected material. They cannot establish real-world recall, protection, false alarms per hour or audibility to a person. Never rely on Earshot to hear a warning.

The [500 generated events](../../site/warnings.html) have reference stems and known event boundaries. That test found 499 correct names, including 496 that also reached the input level over the event. The two experiments have different sources, levels, definitions and denominators. Keep both results visible.

## Verify the numbers

Both ports processed 3,271.975 seconds of audio in three settings. The QNX executable used the restricted AI role in a separate process with the same C detector, mixer and limiter as the browser test. The input was mono duplicated to both channels. A silent, timely main estimate let us test mute. No live scheduling, physical listening or neural separation took place. All **1,636,398** guest block responses agreed with WebAssembly. A decision match includes the code for staying closed. It says nothing about whether the response was useful.

Run from the repository root with Python 3.11 and Node.js. This command reads [the logs](../../docs/evidence/field/recordings.bin.gz), validates input identities, reconstructs the [table](../../docs/evidence/field/recordings.json) and CSV, and processes the eight included recordings again in WebAssembly at all three settings. It uses no network or guest.

```sh
python3 world/recordings/report.py --check
```

### Run the pinned experiment again

Use a separate [prepared checkout](../../BUILD.md) with the deployment from the published build, its licensed compiler, and a secured developer guest on the default ports. The presentation file may differ. Before getting started, stop playback and select Café, normal, horn off and extra tracks off. Leave assertions enabled. The downloader reads public files from the pinned FSD50K mirror and verifies its metadata. The test writes under `world/out/recordings` and refuses to replace a different earlier response.

```sh
set -eu
p=world/.venv/bin/python
w=world/recordings
"$p" "$w/sources.py" --audio
bash "$w/build.sh" host
"$p" "$w/measure.py" controls
"$p" "$w/measure.py" prepare
"$p" "$w/measure.py" wasm
bash infra/start_colima.sh
bash "$w/build.sh" guest
"$p" "$w/measure.py" guest
"$p" "$w/report.py" --compare
```

The comparison prints both probe and controller hashes. It requires identical normalized input, every response code, and matching signal levels to within a relative tolerance of 1e-9 or an absolute tolerance of 1e-12. It leaves the public archive intact. `--publish` is for creating a first archive, and refuses to overwrite different measurements.

[Eduardo Fonseca and colleagues](https://zenodo.org/records/4060432) released the FSD50K dataset under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The credits above identify each uploader, the original file, labels and CC0 declaration. The [protocol](PROTOCOL.md) explains how the files were selected, grouped and transformed.
