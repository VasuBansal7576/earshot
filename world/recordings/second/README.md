# A second opinion on a missed ambulance

[Play the ambulance](../../../site/recordings.html?clip=378257) · [Compare the checks](../../../site/recordings.html#second) · [Protocol](PROTOCOL.md) · [Measured results](../../../docs/evidence/field/second/summary.json)

**Four of five criteria passed. The live detector stays unchanged.** With all sliders muted, the original system returned digital silence for a passing ambulance. The extra model produced a siren flag 780 ms into the same file. About 85% of the file’s input energy remained. This comparison is retrospective. The recording helped motivate the experiment. A fresh set of 331 files gives a better test of the idea.

## What changed on new material?

The [thresholds](thresholds.json) were fixed before we downloaded these sounds. Nine different uploaders contributed the 16 sirens, 13 contributed the 20 horns. The larger group covers 295 other sounds, including instruments. Count one response per file. Sirens and horns require the right label. For the other sounds, count any response.

| New recordings | Original rules | YAMNet alone | Standard rules plus YAMNet flags |
| --- | ---: | ---: | ---: |
| Sirens at −12 dBFS | 14 / 16 | 10 / 16 | 14 / 16 |
| Vehicle horns | 0 / 20 | 12 / 20 | 12 / 20 |
| Other files with any response | 63 / 295 | 5 / 295 | 63 / 295 |
| Sirens at −30 dBFS | 14 / 16 | 9 / 16 | 15 / 16 |
| Vehicle horns | 0 / 20 | 6 / 20 | 6 / 20 |
| Other files with any response | 62 / 295 | 0 / 295 | 62 / 295 |

The first column at the higher level enables the original optional horn rule. The last column disables that rule and combines the standard detector with the two model flags. At the quieter setting the original system ran with the horn option off. The extra model only reports decisions. We made no new measurement of audio restored, perceived loudness or reaction time.

* **Siren improvement failed.** The primary comparison is at the higher level. At 14 of 16 there was no gain. A better result on the quieter repeat cannot fulfil that condition.
* **Horn improvement passed.** There were 12 correct files from six of 13 uploaders. The median flag fell 1.38 seconds from the start of those files. Eight horns still went unidentified. Counting each uploader equally gives a 46% mean hit fraction.
* **Other-file limit passed at its boundary.** The totals are identical at the higher level, but the files changed. A [trumpet](https://freesound.org/s/350419/) now triggered a flag. An [old trombone](https://freesound.org/s/374904/) lost its response. The rule allowed one new file.
* **Generated hour passed.** The extra model produced zero flags on a [single constructed hour](../../../docs/evidence/field/negative-982451.json). The standard detector had one false opening on that material. This is a small, repeated set of backgrounds.
* **Compute budget passed.** The 99th percentile was 7.654 ms across 109,720 measured windows. The maximum was 47.821 ms. None exceeded 60 ms. These calls run four to five times a second. They would not fit inside every six-millisecond output tick.

As a secondary check, the earlier 288 files improved from 20 to 24 correct siren labels out of 34, and from 0 to 10 correct horn labels out of 31 at the higher level. The model also failed completely on one family of generated sirens. It flagged 33 of 100 wails, 94 of 100 yelps and **zero of 100 alternating high/low sirens**. These results give a reason to keep the independently scheduled detector. Never use the prototype for warnings.

[All 2,010 level and file combinations](../../../docs/evidence/field/second/clips.csv) · [Guest windows, timings and receipts](../../../docs/evidence/field/second/windows.zip)

## What the clock measures

The smaller test is deliberately strict. We look back 975 ms at a time. The first decision can arrive 300 ms from the start of a file. Later decisions are 240 ms apart. The rule ignores a window if the model took over 60 ms or its scheduled decision came at or after the end of the file. A file ending earlier still counts. An early label could give a listener more time. File labels do not locate the event or establish what a listener could hear. The energy remaining after a flag can include music, pauses and other sounds.

We selected [thresholds](thresholds.json) on 386 recordings from 219 uploaders, then saved the decision code and thresholds before fetching the 331 check files from 146 different uploaders. The clips from the first [mute test](../README.md) have their own 176 uploaders. A different uploader does not ensure an independent acoustic event. We cannot rule out overlap with the model’s training data.

Google’s [YAMNet](https://github.com/tensorflow/models/tree/bdd08ddf6f23b0ee43f18dc3c531b0ca3daff9cd/research/audioset/yamnet) provided all 521 scores. The [original weights](https://storage.googleapis.com/audioset/yamnet.h5) were fixed. The [class map and hashes](weights.py) identify five siren scores and two vehicle horn scores. A siren needs at least 0.81 once. A horn needs 0.90 once or 0.79 twice in succession. The [algorithm](decision.py) aims to keep as many correct responses as possible across both levels, giving each uploader equal weight within a class and allowing zero off-class flags during calibration.

The guest ran C and QNX ONNX Runtime in a separate process under `earshot_ai_t`, UID and GID 65534. It read mono samples and wrote scores. It had no control connection to the mixer. The existing C detector still decides what you hear. No model from this test is deployed in the live path.

We compared 80 windows against the original TensorFlow implementation, including the front end. The biggest absolute score difference across 41,680 comparisons was below 0.000024. The seven-score output matched the corresponding columns of the full QNX response exactly. Our QNX package printed a CPU vendor diagnostic and 629 duplicate schema registration messages at startup. Each registration named the same source line twice. The collector verifies the complete preamble hash before it accepts any QNX output.

The guest was dedicated to this test. The Mac was scoring a different experiment on two CPU workers. The measurements include feature extraction and model inference inside the guest. They exclude loading the model, transfers, live scheduling alongside other models and microphone or playback delays.

## Check the files

Run these commands in the [prepared project](../../../BUILD.md). The first two need no guest, model downloads, FSD50K audio downloads or network. They use the measured windows, reconstruct the threshold search, verify input and deployment identities, and check all file outcomes and rejection controls.

```sh
s=world/recordings/second
world/.venv/bin/python "$s/score.py" --check
world/.venv/bin/python "$s/tests.py" --archive
```

To run the model on the eight included PCM examples, build the verified conversion on a provisioned Apple Silicon Mac. These commands install a separate TensorFlow reference environment and fetch pinned upstream assets. They assume the [QNX ONNX Runtime packages](../../../models/qnx_ort/PACKAGES.md) have been prepared. The weights and converted model are excluded from the public source tree.

```sh
set -eu
s=world/recordings/second
d=world/out/recordings/second
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 OMP_NUM_THREADS=1
uv venv --python 3.11 "$d/upstream"
uv pip install --only-binary :all: --python "$d/upstream/bin/python" -r "$s/requirements-reference.txt"
uv pip install --only-binary :all: --target "$d/converter" --python models/.venv/bin/python --no-deps h5py==3.14.0
python3 "$s/weights.py" --reference
bash "$s/build.sh" host
models/.venv/bin/python "$s/reference.py" fixtures
"$d/upstream/bin/python" -B "$s/reference.py" tensorflow
PYTHONPATH="$PWD/$d/converter" models/.venv/bin/python "$s/export.py"
models/.venv/bin/python "$s/reference.py" onnx
models/.venv/bin/python "$s/reference.py" host
world/.venv/bin/python "$s/tests.py" --host
world/.venv/bin/python "$s/replay.py" --host
```

For a guest replay, use the [original prepared deployment and detector probe](../README.md#run-the-pinned-experiment-again). With the dedicated development guest idle, build the second probe in the licensed compiler container. This path requires the recorded binary and model identities. A different guest build should be measured separately.

```sh
bash world/recordings/second/build.sh guest
world/.venv/bin/python qnx/low_delay.py world/.venv/bin/python world/recordings/second/replay.py --guest
```

The replay compares fresh model scores to the published QNX scores at both amplitudes. It uses the archived decision clock for the numerical comparison and prints any new over-budget count separately. A new timing sample never overwrites an existing result. [Full acquisition code](run.py) and the [fixed test design](PROTOCOL.md) document how the larger set was collected.

[Eduardo Fonseca and colleagues](https://zenodo.org/records/4060432) released FSD50K under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected, grouped and resampled CC0 clips, normalized their peaks, changed levels and measured the model and rule outputs. [Development credits](development.json) · [Earlier evaluation credits](../clips.json) · [Google model and licence](https://www.kaggle.com/models/google/yamnet/)
