# Narration voice: choice and licence record

Checked 11 December 2026, by reading each page or package record directly (curl, Hugging Face API, PyPI JSON). Quotes below are copied from those pages.

## Decision

**Voice: Kokoro-82M, voice `af_heart`, Hugging Face `hexgrad/Kokoro-82M`, revision `f3ff3571791e39611d31c381e3a41a3af07b4987`.**

- The model card and the Hugging Face API both declare the weights Apache-2.0.
- The code (`kokoro`, `misaki`) is Apache-2.0.
- It is English, and `af_heart` is the card's default warm American female voice. `VOICES.md` grades it "A".
- Caveat: `af_heart`'s own data source is not listed. The card's general training-data statement is quoted below. A stronger claim than "declared Apache-2.0 by the model card" would need the maintainer's data documentation.

Rejected alternative: **Piper** (`rhasspy/piper-voices`). The Piper code is GPL-3.0-or-later (see below), and most of its voices have restrictive or unclear dataset licences.

## 1. Voice weights

### Kokoro-82M (used)

Source: https://huggingface.co/hexgrad/Kokoro-82M (model card, `README.md`)

| Item | Exact text or value |
|---|---|
| Card YAML | `license: apache-2.0` |
| Card, intro | "With Apache-licensed weights, Kokoro can be deployed anywhere from production environments to personal projects." |
| Card, note | "This is an Apache-licensed model, and Kokoro has been deployed in numerous projects and commercial APIs. We welcome the deployment of the model in real use cases." |
| Card, training data | "Kokoro was trained exclusively on **permissive/non-copyrighted audio data** and IPA phoneme labels." |
| Card, footnote 2 | "No synthetic audio from open TTS models or "custom voice clones"" (the card's bracketed footnote marker `[2]`) |
| Card, CC BY items | "The following CC BY audio was part of the dataset used to train Kokoro v1.0." Koniwa `tnc` (CC BY 3.0, under 1 hour) and SIWIS (CC BY 4.0, under 11 hours). |
| HF API tag | `license:apache-2.0`. Source: https://huggingface.co/api/models/hexgrad/Kokoro-82M |
| Revision used | `f3ff3571791e39611d31c381e3a41a3af07b4987` (the `sha` field of the API record) |

Files and hashes (verified by `hashlib` on the files this build downloaded at the revision above):

| File | SHA-256 | Matches |
|---|---|---|
| `kokoro-v1_0.pth` | `496dba118d1a58f5f3db2efc88dbdc216e0483fc89fe6e47ee1f2c53f18ad1e4` | card: "Model SHA256 Hash: `496dba118d1a58f5f3db2efc88dbdc216e0483fc89fe6e47ee1f2c53f18ad1e4`" |
| `config.json` | `5abb01e2403b072bf03d04fde160443e209d7a0dad49a423be15196b9b43c17f` | (no published hash) |
| `voices/af_heart.pt` | `0ab5709b8ffab19bfd849cd11d98f75b60af7733253ad0d67b12382a102cb4ff` | `VOICES.md`: `af_heart` … `0ab5709b` |

Voice list: https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md. `af_heart` is "A" overall. Other English options listed there: `af_bella` (A-), `bf_emma` (British, not tested here).

### Piper voices (rejected)

Source: https://huggingface.co/rhasspy/piper-voices, one `MODEL_CARD` per voice.

| Voice | Exact licence text on the model card | Verdict |
|---|---|---|
| `en_US-libritts_r-medium` | "* License: CC BY 4.0" (dataset http://www.openslr.org/141/) | Permissive, but needs attribution. Not used. Fallback if Kokoro is ever dropped. |
| `en_US-lessac-high` | "* License: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html" (Blizzard 2013 licence, not reviewed here) | Not used. |
| `en_GB-alan-medium` | "All rights reserved ("Copyright 2022 Mycroft AI, All Rights Reserved" in the voice's LICENSE file). **Not licensed for commercial use.**" | Rejected. |
| `en_US-amy-medium` | "* License: See URL" (MycroftAI mimic3-voices, not reviewed here) | Not used. |

## 2. Code

| Package | Licence evidence | Source |
|---|---|---|
| `kokoro` 0.9.4 | LICENSE text is "Apache License Version 2.0, January 2004"; PyPI classifier "License :: OSI Approved :: Apache Software License" | https://github.com/hexgrad/kokoro/blob/main/LICENSE, https://pypi.org/project/kokoro/0.9.4/ |
| `misaki` 0.9.4 (G2P, `misaki[en]`) | LICENSE text is Apache 2.0; PyPI classifier Apache | https://github.com/hexgrad/misaki |
| `en-core-web-sm` 3.8.0 (spaCy model pulled by misaki) | Package metadata `License: MIT` | https://github.com/explosion/spacy-models |
| `torch` 2.15.0, `transformers` 5.27.1 | Apache-2.0 (metadata) | PyPI |

### Dependencies that are **not** permissive (disclosed, not shipped)

These are in the build environment `video/.venv`. They do not go into the video. Output audio is not a derivative of their code. Do not publish the venv.

| Package | Licence | Where it matters |
|---|---|---|
| `phonemizer-fork` 3.3.2 | GPL-3.0 (metadata "GNU GENERAL PUBLIC LICENSE Version 3"; classifier "GPLv3+") | Pulled by `misaki[en]`. |
| `espeakng-loader` 0.2.4 | Licence metadata is empty, so unverified here. It loads espeak-ng, which is GPL-3.0. | Pulled by `misaki[en]`, used for out-of-vocabulary words. |
| Homebrew `espeak-ng` at `/opt/homebrew/bin/espeak-ng` | GPL-3.0 (espeak-ng project) | Installed on this Mac. Not verified whether misaki calls it in this build. |
| `piper-tts` 1.9.1 (not installed, considered) | GPL-3.0-or-later (PyPI JSON `license`) | This is why Piper's code was ruled out. |

## 3. Files this build used

- `video/make_video.py` loads `hexgrad/Kokoro-82M` at the revision above with `KModel(config=..., model=...)` and `KPipeline(...)`, which reads the local weight file.
- Narration is synthesised at speed 1.0, then resampled to 48 kHz.
- No other voice, sample or music file is used in the narration.

## 4. What is still needed before YouTube

1. Keep the credit line for `af_heart`'s data source open until the maintainer's dataset documentation is found. The card covers the model as a whole, not per voice.
2. Credit Kokoro-82M (Apache-2.0) in the description. It is already on the credits card.
3. Do not ship the venv or the Homebrew espeak-ng with the repo.
