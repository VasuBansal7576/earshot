# Cut the English Earshot demonstration

The edit starts with one question in a kitchen. It moves to the QNX phone controller, a two-person recording, a model that dies during the word “sail”, a muted mix with a siren and an excerpt of people designing a remote control. [Read the script](script.py) or [see the project description](../../docs/DEVPOST.md).

This is an optional production workflow for the person preparing the submission. A viewer only needs the exported movie. Rechecking the Earshot results with `make audit` needs no video editor or speech model.

## Sources and edits

* [The source collector](gather.py) reconstructs scene 14 with the measured hearing simulation before lossy encoding. It compares the PCM hashes with [the listening record](../../docs/evidence/field/listening.json). The two excerpts cover the same source interval.
* The second listening comparison uses one matched pair of QNX experiment recordings, offset by 174 frames for the fitted return. It represents two simulated views of the same conversation. The measured speaker decision was offline.
* The audio under the crash is the original returned [stereo waveform](../../site/listen/crash/word-out.wav). The highlighted word, held blocks and fallback come from the [recorded timeline](../../docs/evidence/field/word-blocks.csv). The siren comes from the [virtual sound driver experiment](../../site/listen/device/index.json).
* The separate passing ambulance example shows [one input recording and its silent QNX result](../../site/recordings.html). The film shows the complete input waveform and narrates the result without playing the clip. The listening page lets you compare the input and muted mix.
* The [AMI excerpt](../../site/listen/meeting/index.json) uses two table microphones and the unfitted QNX return, offset by 64 frames. The last line answers a question about the meeting.
* The narration is generated locally with [Kokoro-82M and af_heart](../VOICE_LICENCE.md). The [mixer](sound.py) resamples to stereo 48 kHz, measures each complete excerpt and matches loudness within each comparison. Only the recording edges receive a short fade. The audio demonstrations stay at their original speed. The edit uses no added music.
* A muted phone-sized Chromium session records the real QNX controller. The screen crop and tap markers share one clock with the captured telemetry. The three visual segments are retimed to the narration. The verification report records each speed. Two taps request one actual restart during a separate kitchen session. The phone display, process IDs, guest acknowledgement and stable backup are checked against that session. The spoken “sail” example comes from the earlier trace. Shell excerpts are typeset from the command responses. The level bars, clocks, summary graphics and word highlights are editorial overlays.
* The film has built-in captions. The English sidecars also include the answer during the first listening challenge. The local entry page lets the reader seek by chapter or caption. [Asset sources and changes](../../ASSETS.md) · [CIPIC notice](../../world/ASSETS.md) · [Acknowledgments](../../CREDITS.md)

## Prepare the editor

Use the recorded macOS environment in [BUILD](../../BUILD.md). The renderer expects local Georgia, Arial and Menlo fonts, FFmpeg with libx264, ffprobe, recent Chrome, a prepared hearing environment, the original private hearing captures, and an idle secured development guest at the standard ports. It uses the [browser test dependencies](../../tests/package.json). Do not run another controller, measurement or stream at the same time.

These commands start at the Earshot Git root. Only the setup step fetches the voice and the optional speech recognizer. Binaries, raw screen recordings and voice weights stay out of the source archive.

```sh
uv venv --python 3.11 video/.venv
uv pip install --python video/.venv/bin/python -r video/requirements.final.txt
npm ci --prefix tests
video/.venv/bin/python - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download('hexgrad/Kokoro-82M', revision='f3ff3571791e39611d31c381e3a41a3af07b4987',
                  allow_patterns=['config.json', 'kokoro-v1_0.pth', 'voices/af_heart.pt'])
snapshot_download('Systran/faster-whisper-small.en', revision='d1d751a5f8271d482d14ca55d9e2deeebbae577f',
                  allow_patterns=['model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt'])
PY
```

## Record, render and check

```sh
hearing/.venv/bin/python video/entry/gather.py
world/.venv/bin/python video/entry/record.py
video/.venv/bin/python video/entry/sound.py
video/.venv/bin/python video/entry/render.py
video/.venv/bin/python video/entry/render.py --movie
video/.venv/bin/python video/entry/verify.py --asr
```

Check the contact sheets in `video/out/entry/frames` before encoding. Review `video/out/entry/asr.json` against the script and annotation records. Recognition errors are useful review prompts and cannot establish what a listener heard. A successful capture selects its own timestamped folder. A failed capture cannot replace the last valid one.

[The verifier](verify.py) decodes every video frame, checks dimensions, timestamps, stream lengths, captions, stereo loudness, peaks and signal changes after AAC, then compares the rendered inputs with the current source files. Any change to the cited measurements, edit code, subtitles or film requires a new render and verification.

## Assemble a local copy

Prepare [the codelab tool and contribution drafts](../../contributions/README.md) first. Use a committed Git revision with a clean working tree. The packager creates a new directory, checks its contents and refuses to overwrite an existing kit.

```sh
world/.venv/bin/python video/entry/package.py "$HOME/Desktop/Earshot-Submission" --claat "$GOBIN/claat"
node tests/entry.cjs "$HOME/Desktop/Earshot-Submission" out/entry-check
(cd "$HOME/Desktop/Earshot-Submission" && shasum -a 256 -c SHA256SUMS)
```

Open `Open Earshot.html` in the new directory. The movie, English transcript, offline demo and archive are local. The proposed public addresses in the copy require a separate publication and signed-out access check. [Review the submission requirements](../../docs/RULES_CHECK.md).
