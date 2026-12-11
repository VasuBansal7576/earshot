# Credits and third-party notices

Earshot builds on upstream research, tools and recorded assets. Its original code uses the root [MIT licence](LICENSE); that licence does not relicense dependencies, recordings, models or QNX. Retain applicable copyright and permission texts with distributed copies. This record uses the repository's provenance files, not a fresh legal audit.

## Research model and inference

- **UW Aurchestra:** Seunghyun Oh, Malek Itani, Aseem Gauri and Shyamnath Gollakota, *Fine-grained Soundscape Control for Augmented Hearing*. [Paper](https://arxiv.org/abs/2603.00395v3), [ACM DOI](https://doi.org/10.1145/3745756.3809210), [upstream code](https://github.com/ooshyun/fine_grained_soundscape_control). Tested commit `135eaeb99834f92ff3afb6e58843f0f564ef2105`; weights revision `5197565959392e3a56376908cfb4a984c0f7c768`. The pinned README explicitly declares code **MIT**; the weight card declares MIT. No standalone upstream licence/copyright text was found at those revisions, and none is invented here. Paper publication rights and mixed dataset rights are separate from code rights. Identities, hashes and declaration evidence: [models/PROVENANCE](models/PROVENANCE.md).
- **ONNX Runtime / Microsoft:** MIT; official QNX runtime and development packages are `1.24.4-r0`, aarch64. Exact URLs, hashes and declarations: [PACKAGES](models/qnx_ort/PACKAGES.md). The retained ORT licence (local `models/qnx_ort/downloads/onnxruntime-LICENSE`) contains Microsoft's notice. The dependency closure has additional Apache, BSD, ICU, Zlib and GPL/LGPL declarations; it is not uniformly MIT. Preserve the full ledger and applicable notices/source obligations.
- **QNX ports and qverify:** QNX's build recipes informed the package route; qverify's SONAME mapping informed the attributed fetcher. Exact revisions and distinct rights: [PROVENANCE](models/PROVENANCE.md). No blanket licence for the ports recipes is inferred.

## Platform and hearing-science tools

- **qnx-hvf / zzunkie:** tool and tests **Apache-2.0**; QEMU patches and patched prebuilt **GPL-2.0-or-later**. Pinned checkout, patched release, binary hash and corresponding-source links: [infra/QNX_HVF_NOTES](infra/QNX_HVF_NOTES.md). Preserve notices and corresponding-source arrangements if redistributing the emulator.
- **QNX SDP and target software:** proprietary, obtained through authorized myQNX access. Not covered by Earshot's MIT licence; obtain your own installation using [BUILD](BUILD.md) and [QNX_INSTALL](infra/QNX_INSTALL.md). Do not assume the SDK, activation state or guest system image is redistributable.
- **Clarity Challenge / pyclarity:** MIT, The PyClarity Team. Used for MSBG illustrations, HASPI evaluation and NAL-R/compressor references. pyclarity `0.9.0` and source commit `9df6486fb0bddc7619b3b99f1b3a5c72c109a3ec` are recorded in [hearing/REPORT](hearing/REPORT.md). Preserve [hearing/LICENSE-clarity.txt](hearing/LICENSE-clarity.txt) and [core/LICENSE-clarity.txt](core/LICENSE-clarity.txt). This records the Python toolkit's licence, not a separate audit of original MATLAB implementations.

## Speech, spatialization and world scenes

**LibriSpeech test-clean:** Vassil Panayotov et al., derived from LibriVox, **CC BY 4.0**. [Corpus source](https://www.openslr.org/12/), [licence](https://creativecommons.org/licenses/by/4.0/). Retained source declaration and archive identities: [models/PROVENANCE](models/PROVENANCE.md); world speech/reader attribution: [world/ASSETS](world/ASSETS.md). Individual source members are recorded in scene metadata and the model demo metadata below. Modifications include concatenation/cropping, resampling, level adjustment, spatial filtering, mixing, neural processing and encoding; hearing examples also apply simulation. Include the attribution with derived media, site audio and the video description:

> Speech audio from the LibriSpeech ASR corpus (test-clean) by Vassil Panayotov et al., derived from LibriVox public-domain recordings, licensed under CC BY 4.0. Source: openslr.org/12; modified for Earshot research demonstrations.

**CIPIC HRTF Database:** copyright The Regents of the University of California; **not public domain**. Its notice permits educational, research and commercial use while requiring reproduction of present copyright notices. The complete copyright, disclaimer and permission text is retained in [world/ASSETS](world/ASSETS.md), world notice (local `world/assets/cipic/read_me.txt`) and model demo notice (local `models/out/demo/CIPIC-NOTICE.txt`). Preserve that full notice with the relevant material. Source mirror and exact world HRIR files: [ASSETS](world/ASSETS.md).

**World environmental sounds:** selected Freesound clips are **CC0**, with per-file title, creator, URL and verification in [world/ASSETS](world/ASSETS.md). Scene metadata embeds selected credits. Original music, sirens and home sounds are synthesized by [world/synth.py](world/synth.py); the removed external music/café assets listed in ASSETS are excluded.

## FSD50K assets used by model listening demos

FSD50K curation: Eduardo Fonseca, Xavier Favory, Jordi Pons, Frederic Font and Xavier Serra, **CC BY 4.0** dataset attribution. This does not replace each recording's licence. The demo ledger (local `models/out/demo/README.md`) and per-scene metadata establish actual reuse:

| File and creator | Original recording and licence | Used in demos; local evidence |
|---|---|---|
| `Air_Mover.wav`, Krisboruff | [Freesound](https://freesound.org/s/17769/), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | office, street, applause; office (local `models/out/demo/01_office/metadata.json`), street (local `models/out/demo/02_street/metadata.json`), applause (local `models/out/demo/03_applause/metadata.json`) |
| `Car drive by 06.WAV`, luminadii | [Freesound](https://freesound.org/s/336757/), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | street; metadata (local `models/out/demo/02_street/metadata.json`) |
| `polite_applause_03.wav`, joedeshon | [Freesound](https://freesound.org/s/119023/), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) | applause; metadata (local `models/out/demo/03_applause/metadata.json`) |
| `siren`, SamsterBirdies | [Freesound](https://freesound.org/s/371179/), [CC0](https://creativecommons.org/publicdomain/zero/1.0/) | office, street, applause; demo ledger (local `models/out/demo/README.md`) |

Modifications include resampling, cropping/padding, level adjustment, CIPIC filtering, mixing and model processing. The upstream mini pool also contains restricted TAU/MUSDB/ESC material used for local evaluation; the recommended listening demos exclude it. Check [PROVENANCE](models/PROVENANCE.md) and the per-file evaluation ledger (local `models/downloads/quality/used-mini-asset-licenses.json`) before redistributing additional evaluation assets.

## Listening room, audio lab and film

The current [site manifest](site/data.json) and [site report](site/REPORT.md) identify Mac-reference office/street/applause clips derived from `models/out/demo`, carrying the FSD50K/Freesound, LibriSpeech and CIPIC credits above. Original world-scene mixes carry LibriSpeech, CIPIC and selected CC0 credits from [world/ASSETS](world/ASSETS.md). MSBG reference clips from `hearing/out` carry the LibriSpeech attribution and Clarity toolkit credit; they are illustrations, not guest hearing measurements.

The [listening room](site/index.html) uses 30 original stereo mixes and the corresponding real QNX outputs, with alignment, constant-gain loudness matching, optional offline Clarity simulation and MP3 encoding. The kitchen WAV is a copy of the unprocessed scene input. The kitchen dialogue in the film comes from LibriSpeech test-clean utterance `2094-142345-0053`. The café clip uses the guest recording made during the third forced stop. The film and replay pair it with an edited view of the actual guest terminal. No FSD50K reference stems are in that film. See the [audio notes](docs/evidence/README.md) and the [LibriSpeech and CIPIC notices](world/ASSETS.md).

## Narration

**Kokoro-82M / hexgrad**, voice `af_heart`, weights revision `f3ff3571791e39611d31c381e3a41a3af07b4987`: declared **Apache-2.0** in its model card. The `kokoro` and `misaki` code is also Apache-licensed; hashes and declarations are retained in [video/VOICE_LICENCE](video/VOICE_LICENCE.md). No per-voice dataset audit is claimed. Specific `af_heart` training-data attribution remains **TBD** because that source is not documented there. GPL build dependencies are disclosed in the voice record; the virtual environment is not shipped as part of the video. Piper was considered and rejected, not used.

## Extended listening room

- [WeSpeaker ResNet34-LM ONNX](https://huggingface.co/onnx-community/wespeaker-voxceleb-resnet34-LM), ONNX Community conversion of WeSpeaker, model card CC BY 4.0. Used for speaker embeddings on the host.
- [SepFormer Libri2Mix ONNX](https://huggingface.co/codebucketsolutions/sepformer-libri2mix-onnx), CodeBucket Solutions conversion of SpeechBrain SepFormer, model card Apache-2.0. Used for two-speaker separation on the host. [Pinned revisions and hashes](models/fetch_voice.py). The weights are downloaded locally.
- UW's [Aurchestra release](https://huggingface.co/ooshyun/fine_grained_soundscape_control) supplies the speech checkpoints, the five-output GridNet model for recorded stems and the five-output MLPNet model for the optional live mixer. The [production manifest](models/qnx_ort/production/selection.json) identifies the exported graphs. Each user prepares their own models. [The original plan](docs/earshot-original-idea.html) took inspiration from [Look Once to Hear](https://github.com/vb000/LookOnceToHear) and [Proactive Hearing Assistants](https://github.com/guilinhu/proactive_hearing_assistant). Earshot's host-side enrollment and turn matching use different methods.
- The two-reader samples and staged exchange use different passages of **LibriSpeech test-clean** by Vassil Panayotov et al., [OpenSLR 12](https://www.openslr.org/12/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include excerpts, fades, mixing, voice separation, QNX processing and MP3 encoding. See [utterance IDs](docs/evidence/full/voice.json). Studio PCM files are remixed estimates of the [attributed world scenes](world/ASSETS.md), with their [source manifest](world/source_manifest.json). Compact evaluation data are used for numerical results only.
- The optional reference path adapts the NAL-R design, Linkwitz–Riley crossover and QMUL compressor in PyClarity 0.9.0, MIT. See [notice](core/NOTICE.md) and [licence](core/LICENSE-clarity.txt). The QR remote uses [python-qrcode](https://github.com/lincolnloop/python-qrcode) and [aiohttp](https://github.com/aio-libs/aiohttp). AI tools assisted with code, tests, research and presentation.
