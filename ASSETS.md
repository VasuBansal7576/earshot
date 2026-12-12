# Sound, models and attribution

[Project credits](CREDITS.md) · [Original recording notices](world/ASSETS.md) · [Six long scenes and 200 test scenes](docs/evidence/field/scenes.csv) · [Complete scene recipes](docs/evidence/field/scenes.jsonl.gz)

Earshot’s own code is released under the [MIT licence](LICENSE). The recordings, model releases, libraries and platform software retain their own terms. The public archive includes listening examples, trained Earshot filters and evidence. QNX images, vendor binaries, SDK credentials, third-party checkpoints and raw training corpora stay outside the archive.

## Find a recording

| In the app | Where it came from | What changed |
| --- | --- | --- |
| [Catch the sentence](site/index.html), [blind comparisons](site/compare.html), [offline edition](site/offline.html) | [30 questions and reader IDs](docs/evidence/field/phrases.json), [studio and hearing input recipes](docs/evidence/field/scenes.csv) | Stereo synthesis, guest processing, 174-sample delay trim, optional moderate Clarity MSBG simulation, one gain per track and MP3 encoding. [Decoded levels and hashes](docs/evidence/field/listening.json) |
| [Across the table](site/index.html#meeting) | AMI Consortium, [AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/), ES2002a, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Three 12-second cuts. Table channels 01 and 05 paired as stereo. Separate guest processing and duplicated headset mix for comparison. [Exact source ranges](docs/evidence/field/meeting_inputs.json) |
| [Two readers](site/index.html#voices) | [LibriSpeech passages](docs/evidence/full/voice.json) | Staged exchange, excerpts, equal-level overlap, separated voices, guest mix and MP3 encoding. [QNX returns](docs/evidence/full/voice_qnx.json) |
| [Face forward](site/front.html) and [Follow a voice](site/turn.html) | [Directional trial inputs](docs/evidence/field/direction_trials.jsonl), [turns and speakers](docs/evidence/field/turn_trials.jsonl) | LibriSpeech test-clean speech, simulated reflections, measured CIPIC ear responses and levels. Includes desired speakers alone, mixtures, directional estimates and [QNX outputs](docs/evidence/field/turn_qnx.json). |
| [Restart](site/index.html#fault), [priority](site/priority.html), [duplex device](site/device.html) | Scripted sound scenes. [Restart recordings](site/listen/crash/index.json), [transport hashes](site/listen/pressure/index.json), [device evidence](docs/evidence/field/sound.json) | Real guest returns, original sample order. Timing replays and slower playback are labelled. The virtual sound device is file-backed. |
| [Warning gallery](site/warnings.html), [mute test](site/guard.html) | [Source ledger](docs/evidence/field/alarm_credits.json), [warning synthesis](world/synth.py), [browser fixtures](web/fixtures.py) | Generated patterns, pitch sweeps, interference, level scaling and stereo processing. [Matched input and output](docs/evidence/field/alarm_playback.json) |
| [Studio](site/studio.html) | The first 30 evaluation rooms. [Channel scales and guest hashes](docs/evidence/full/studio.json) | Each file holds two room channels and 20 QNX estimates. One scale per scene converts the original floats to signed 16-bit samples. FLAC preserves those samples. The browser reconstructs the stereo remainder and checks the recording before playback. |
| [Earlier audio lab](site/lab.html) | [Archive manifest](site/data.json) and the [FSD50K and Freesound ledger](CREDITS.md) | Long demonstrations from the earlier guest and separate host reference recordings. Historical measurements and supervision differ from the current system. |

## Speech and spatial audio

Speech from the [LibriSpeech ASR corpus](https://www.openslr.org/12/) by Vassil Panayotov, Guoguo Chen, Daniel Povey and Sanjeev Khudanpur, derived from LibriVox recordings, is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Earshot uses dev-clean for directional model development and test-clean for the listening demonstrations. Changes include excerpts, resampling, positioning, mixing, adding effects, filtering, processing and encoding. No endorsement by the readers is implied.

The CIPIC HRTF Database is copyright © 2001 The Regents of the University of California. Keep the [complete notice](world/ASSETS.md#2-head-related-transfer-functions-hrtfs). Other ambience in the generated worlds comes from [12 Freesound sources](world/source_manifest.json) under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). The source ledger includes the creators and URLs. The test melody, home sounds and warning patterns use the project’s own synthesizer.

The application uses UW Aurchestra, WeSpeaker and SepFormer. See [model provenance](models/PROVENANCE.md), [verified input digests](models/app_inputs.json) and [voice checkpoints](models/fetch_voice.py). Parts of the upstream evaluation pool have separate recording restrictions. The meter and shortcut reports include names and scores from those tests. No upstream evaluation audio is bundled for these two experiments. [Compiler notices](web/licenses) accompany the WebAssembly builds.

## Check or reproduce a scene

Run `make audit` to check the public evidence, including the scene index, with no QNX image. Each row in the compressed recipe file contains the positions, dry reference, source credits, timing, levels and individual WAV hashes. The mix digest covers interleaved little-endian float32 samples at 16 kHz, matching what went into the QNX stream. To inspect the first café evaluation scene, run

```sh
gzip -dc docs/evidence/field/scenes.jsonl.gz | sed -n '7p' | python3 -m json.tool
```

After [setup](BUILD.md), run `world/.venv/bin/python world/recipes.py --compare` to compare all 206 local renders including the isolated sound stems. A different codec build or resampler can change a hash. Keep mismatching evidence with its own build. The audio in these examples is available for research and listening and does not measure any person’s hearing.
