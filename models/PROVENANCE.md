# Provenance — Aurchestra feasibility probe

Measured/downloaded on 2026-12-11. All files created under `/Users/vasu/Desktop/Earshot/models/`; no project commit made.

## Verified identities

- Paper: [Fine-grained Soundscape Control for Augmented Hearing, arXiv 2603.00395v3](https://arxiv.org/abs/2603.00395v3). Authors Seunghyun Oh, Malek Itani, Aseem Gauri, Shyamnath Gollakota; arXiv identifies MobiSys 2026 and [ACM DOI 10.1145/3745756.3809210](https://doi.org/10.1145/3745756.3809210). Local HTML: `downloads/paper.html`.
- Code: https://github.com/ooshyun/fine_grained_soundscape_control.git ; exact tested commit `135eaeb99834f92ff3afb6e58843f0f564ef2105`. Shallow clone, no submodules required for TFGridNet. Local `upstream/` remains unmodified (generated Python caches only).
- Weights: https://huggingface.co/ooshyun/fine_grained_soundscape_control ; exact revision `5197565959392e3a56376908cfb4a984c0f7c768`. Downloaded actual binary checkpoints, not LFS pointer files. Strict state dict loading succeeds for all four variants.
- Hugging Face model card declares `license: mit`; **there is no MIT licence text file in the model repository or tested code tree**. GitHub metadata returns `license: null`; `/license` returns HTTP 404 (`downloads/github-license.json`). The pinned README explicitly declares the code MIT-licensed (lines 98 and 379–381), and paper Appendix D independently states “Code licenses: MIT”. The first probe missed those declarations; the code MIT declaration is now verified. A standalone MIT licence/copyright text file remains absent; none has been invented or borrowed.
- Checkpoint filenames: `best.pt` is the main measured artifact for each variant; `last.pt` downloaded for small/big quality controls because upstream `load_pretrained` prefers last. Their measurements are labelled separately.

## Exact asset URLs and hashes

`downloads/urls.json` maps every remotely fetched asset to its exact URL, including immutable HF revision paths. `SHA256SUMS.tsv` records byte sizes and SHA256 for every downloaded file, extracted audio asset, generated ONNX/WAV/measurement, and tracked upstream source file. The key binary/config hashes are:

| File | Bytes | SHA256 |
|---|---:|---|
| `downloads/big/checkpoints/best.pt` | 9,403,171 | `da4df626b2febdcbd8c79df6ee3dff1b9d2711e1c120db0302682df2d9d088ef` |
| `downloads/big/checkpoints/last.pt` | 10,491,819 | `f31c74014305e5e862c03ba92ed46e9f9fb606b6d1acab7b6cbfb7928e9a1e87` |
| `downloads/big/config.json` | 5,408 | `be07ec68f0d344f80f4d440bcdd79045ea0c41873dcd2da76e9b569694b671c9` |
| `downloads/big20/checkpoints/best.pt` | 9,584,779 | `91e7ba3929aadee9152fd65020cbbad7ddf31863895bfe33df5c4fb2dc0847db` |
| `downloads/big20/config.json` | 5,379 | `1542387b3e277cfbba112218df50fee834c72f08c5ed11e226ed58c7740c74e1` |
| `downloads/big5/checkpoints/best.pt` | 11,225,447 | `70a046bb1d7e8fcbd7f4cbce0bb88261034389d64c7988b1579bcdfb4399e300` |
| `downloads/big5/config.json` | 5,397 | `ff94b966faaa587901802bcadb27df5a61a2e8edf97b5f78acb9e2cc459b17c8` |
| `downloads/small/checkpoints/best.pt` | 6,959,803 | `a708413daf8ac680a190f537bb046b3c337f20dee1473ed2a6b8a2f4d1cc3d16` |
| `downloads/small/checkpoints/last.pt` | 10,380,747 | `38e9c07a39d9a0f4aa93367c5742c5bc22cf1dc8f5d37a3c45acf8a5a93c455f` |
| `downloads/small/config.json` | 5,409 | `54a3d8db6f16c07566bcf53ead6b3f72b0c2af5ba53a3c357727d8d71c2e21f6` |
| `downloads/test-clean.tar.gz` | 346,663,984 | `39fde525e59672dc6d1551919b1478f724438a95aa55f874b576be21967e6c23` |


There are 406,374,643 bytes of retained downloaded/extracted assets (some extracted files duplicate archive content). The official speech archive is ~346 MB, checkpoint assets are ~59 MB, and uv logged ~200–250 MB of compressed wheels; source clone is a few MB. No 125 GB dataset or SED model was fetched. Total download remained well below 5 GB; whole working tree including extracted packages/cache was about 2.2 GB. `logs/install.log` records packages downloaded. `requirements.lock.txt` pins installed versions.

## Licence file text — exact, not substituted

Code: **README declares MIT**, corroborated by paper Appendix D. No standalone LICENSE/COPYING file found at the tested commit; GitHub `/license`: HTTP 404. The API result is a missing-file observation, not proof that the README lacks a licence declaration.
Weights: **no LICENSE file present**; card YAML declaration only: `license: mit`.

Official LibriSpeech archive's `LibriSpeech/LICENSE.TXT`, copied verbatim below and saved as `downloads/LICENSE.TXT`:

```text
LibriSpeech (c) 2014 by Vassil Panayotov

LibriSpeech ASR corpus is licensed under a
Creative Commons Attribution 4.0 International License.

See <http://creativecommons.org/licenses/by/4.0/>.
```

Speech attribution: LibriSpeech (Vassil Panayotov, 2014), derived from LibriVox; [OpenSLR SLR12](https://www.openslr.org/12/), CC BY 4.0. Exact archive URL `https://www.openslr.org/resources/12/test-clean.tar.gz`. Used members are in `out/audio.json`; only their audio is concatenated/cropped to 12 seconds. Archive `README.TXT`, `SPEAKERS.TXT`, `CHAPTERS.TXT` are preserved locally. Spatialization and additive noise/siren are newly generated by `make_audio.py`; generated noise/siren are dedicated CC0. Combined speech-containing clips retain CC BY 4.0 attribution.

This is synthetic binaural audio: actual recorded speech plus generated interference with independent interaural delay/level cues, not a recording from ear microphones and not a CIPIC convolution. The learned checkpoint outputs mono tracks, as in its training code.

## Quality follow-up: verified code licence declarations (correction)

The initial probe treated GitHub's missing LICENSE file/API result as if no code licence declaration could be verified. That inference was too strong. At the **same tested commit**, README line 98 states exactly:

> This repository (code) is MIT-licensed.

README lines 379–381 separately state:

```text
## License

MIT
```

Source: [pinned README](https://github.com/ooshyun/fine_grained_soundscape_control/blob/135eaeb99834f92ff3afb6e58843f0f564ef2105/README.md#license). No separate LICENSE/COPYING file or pyproject licence field was found; the README declaration is nevertheless explicit. `pyproject.toml` contains Ruff settings only; no `setup.py` exists.

Paper v3, Appendix D.2, independently states exactly:

> Code licenses: MIT

And separately:

> Data licenses: Mixed per dataset (CC-BY, CC-BY-NC, academic)

Source: [paper artifact appendix](https://arxiv.org/html/2603.00395v3#A4.SS2). The paper's CC BY 4.0 publication licence is distinct from its code MIT declaration. The artifact links the same repository, weights, and supplied mini dataset; no separate project-page declaration was needed to establish what the authors state.

### Supplied mini dataset and actual reuse terms

The README and paper recommend a mini dataset. Downloaded **216,707,376 bytes** from `https://huggingface.co/datasets/ooshyun/fine-grained-soundscape/resolve/5e2e67ca0d22193d5a80c0ff10acd7411933eb2d/BinauralCuratedDataset_mini.tar.gz`. This is a source pool, not pre-rendered eval mixtures; there were no ready-made mixture/target pairs to use first. The earlier underscore dataset URL used by the code's raw downloader is stale (HTTP 401/404); the README's hyphenated dataset URL works.

The mini pool includes mixed licences, including restricted TAU/MUSDB18 content. It is used for local experimental evaluation only. Exact original filenames, source URLs, per-file FSD50K uploader/licence metadata and ESC per-clip credit lines are in `downloads/quality/used-mini-asset-licenses.json`. Official ESC licence text is `downloads/quality/ESC50-LICENSE.txt`. Official TAU licence is `downloads/quality/TAU-doc/TAU-urban-acoustic-scenes-2019-development/LICENSE` (fetched from Zenodo's small documentation ZIP), which limits use to experimental/non-commercial purposes. No restricted TAU/MUSDB18/ESC package audio is included in the recommended listening demos; their permissive FSD50K ambience/interferer files are reused from the mini pool with original per-clip attribution.

CIPIC is described as public domain by the upstream card, but its actual notice says UC Regents copyright with a grant for educational, research or commercial use and retention of copyright notices. Full exact notice retained as `downloads/quality/CIPIC-read_me.txt`; that notice governs these HRIR assets.

Recommended demos instead use LibriSpeech CC BY 4.0 speech, FSD50K per-file CC BY 3.0 ambience/interferers and a CC0 siren, together with CIPIC's permission notice. Metadata for each demo includes the original Freesound title/uploader/licence and LibriSpeech archive members. FSD50K curation attribution: Fonseca, Favory, Pons, Font and Serra, FSD50K (CC BY 4.0); per-clip rights remain as recorded.


## QNX inference route provenance (2026-12-11)

Production exports are `out/big-last.onnx` and `out/small-last.onnx`; they use the pinned `last.pt` checkpoints already identified above. `ref_vectors/{big,small}-last/manifest.json` identifies checkpoint, ONNX, source audio, layout, dtype, sizes and SHA-256 for every golden file. Long-stream references loop the same real normalized source, carry neural state continuously for 10,000 blocks, and have separate manifests. No new audio licence is introduced.

- Official runtime: [onnxruntime-1.24.4-r0.apk](https://repo.oss.qnx.com/8.0.5/extra/aarch64/onnxruntime-1.24.4-r0.apk), **10,907,632 bytes**, SHA256 `151e4cf54ba2fecd6366704ce64ffe4a292de5f971aefc0afe71bc99129be0ae`. Downloaded from the QNX public package repository, architecture `aarch64`, APKINDEX licence `MIT`. Actual ELF e_machine is 183; execution on the QNX8 ARM64 guest independently verifies architecture and loader compatibility.
- Header package: `onnxruntime-dev-1.24.4-r0`, same official repository. Entire resolved runtime/header closure: **90 packages, 18,050,802 downloaded APK bytes**. Every exact URL, byte count, SHA256 and declared licence is in [PACKAGES.md](qnx_ort/PACKAGES.md) and `qnx_ort/packages/manifest.json`. Hashes were computed locally; no package-signature validation is claimed. Package declarations include Apache-2.0, BSD-3-Clause, ICU, MIT, Zlib and `GPL-3.0-or-later AND LGPL-2.1-or-later`; do not label the dependency bundle uniformly MIT. Guest/SDK base libraries are not redistributed in it.
- [qnx-ports/build-files](https://github.com/qnx-ports/build-files), commit `445c4026dfc3abe0b2314355bb974073829e0484`. Read `ports/onnxruntime/README.md`, `common.mk`, `qnx.nto.toolchain.cmake`, `install_all.sh`. No root standalone LICENSE file found in this checkout; no blanket recipe licence inferred. The documented ORT source branch `qnx-v1.23.2` resolves to `1fd5b38211fc88d07fff8dbd0fe183aaa312469e`. Full source build was not run: a real official ARM64 binary is available and executes.
- [qverify](https://github.com/Rebell-Leader/qverify), commit `57d3aca733fab442799ffa61c18958c48f6231fa`. Own `LICENSE` is Apache-2.0; `THIRD_PARTY.md` separately identifies ORT MIT and dependencies. Its demonstrated target is **x86_64 QNX8**, not ARM64. Its SONAME mapping informed the attributed fetcher; the ARM64 proof is our own APK/ELF/guest execution.
- [Valiant Joy entry](https://devpost.com/software/edge-ai-toolkit-14x-smaller-8-9x-faster-on-edge-hardware) describes Qualcomm QCS6490 and Qualcomm AI Hub jobs. No QNX build/runtime proof was found; that claim remains unverified and was not used.
- SDK and host image are existing infra assets, used without editing the SDK or infra. The private licensed cache under `qnx_ort/license-private/` is excluded from all shareable manifests/packages. Never publish it.

Exact ORT source licence from `https://raw.githubusercontent.com/qnx-ports/onnxruntime/1fd5b38211fc88d07fff8dbd0fe183aaa312469e/LICENSE` (1073 bytes, SHA256 `2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c`), saved as `qnx_ort/downloads/onnxruntime-LICENSE`:

```text
MIT License

Copyright (c) Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

`QNX_SHA256SUMS.tsv` is the current task's artifact snapshot. Older `SHA256SUMS.tsv` and `QUALITY_SHA256SUMS.tsv` describe their original snapshots: shared script updates in this follow-up can invalidate their script entries, while prior accepted measurement/audio artifacts are retained. No commit was made.
