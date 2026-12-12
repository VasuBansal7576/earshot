# Earshot film narration

The English narration is synthetic. The [mixer](entry/sound.py) uses hexgrad’s Kokoro-82M and its `af_heart` voice with the default speed setting of 1.04. It converts the generated audio to 48 kHz stereo, matches loudness between narrated lines and leaves gaps for listening. The [script](entry/script.py), [editor setup](entry/README.md) and [audio credits](../ASSETS.md) distinguish this voice from the people in the recordings. The entry kit includes the rendered soundtrack, a disclosure on screen and a credit in the proposed YouTube description.

## Model and voice

The publisher’s [model card](https://huggingface.co/hexgrad/Kokoro-82M) identifies the model as Apache-2.0. Its [voice list](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) identifies `af_heart` by the digest prefix `0ab5709b`. The card describes training data at the model level. The listing does not establish a separate dataset provenance for this individual voice.

These are the actual inputs pinned to [revision f3ff3571](https://huggingface.co/hexgrad/Kokoro-82M/tree/f3ff3571791e39611d31c381e3a41a3af07b4987). The mixer verifies the three complete hashes before loading the model. The weights stay out of the archive.

| Input | SHA-256 |
| --- | --- |
| `kokoro-v1_0.pth` | `496dba118d1a58f5f3db2efc88dbdc216e0483fc89fe6e47ee1f2c53f18ad1e4` |
| `config.json` | `5abb01e2403b072bf03d04fde160443e209d7a0dad49a423be15196b9b43c17f` |
| `voices/af_heart.pt` | `0ab5709b8ffab19bfd849cd11d98f75b60af7733253ad0d67b12382a102cb4ff` |

## Editor dependencies

The [pinned environment](requirements.final.txt) describes the local production tools. The table records selected declarations in the installed package metadata on 12 December 2026. Check the respective notices before redistributing any tools. The source archive excludes the installed packages, the virtual environment and system binaries.

| Package | Declared licence or limitation |
| --- | --- |
| [kokoro](https://github.com/hexgrad/kokoro) 0.9.4 and [misaki](https://github.com/hexgrad/misaki) 0.9.4 | Apache-2.0 |
| [en-core-web-sm](https://github.com/explosion/spacy-models) 3.8.0 | MIT |
| transformers 5.27.1 | Apache-2.0 |
| [torch](https://github.com/pytorch/pytorch/blob/main/LICENSE) 2.15.0 | The installed wheel declares Apache-2.0, Apache-2.0 with LLVM exception, BSD-2-Clause, BSD-3-Clause, BSL-1.0, ISC, MIT and Zlib. |
| phonemizer-fork 3.3.2 | GPL version 3 |
| espeakng-loader 0.2.4 | Its licence metadata is empty. The separate [eSpeak NG project](https://github.com/espeak-ng/espeak-ng) uses GPL version 3 or later. |
