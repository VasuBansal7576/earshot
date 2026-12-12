# Local contribution drafts

Three ways to reuse parts of Earshot. Nothing here opens an issue, sends a pull request or represents an upstream endorsement. References to an unpublished Earshot commit need a check before sending.

## Use a QNX kernel event to explain a sound

[Read the lesson](../docs/CODELAB.md) and run `make lesson`. The exercise works from the public trace and stereo return. [The interactive version](../site/trace.html) adds a second recording and three questions. For the hackathon, the public lesson URL goes in the codelab field.

To prepare a contribution for [QNX codelabs](https://github.com/qnx/codelabs), start in an Earshot Git checkout. The following commands use Go and the [QNX fork of claat](https://github.com/qnx/tools/tree/e385f1d0eb8697b2e5ea626c877553864a11deb0/claat). All generated files stay under `out`.

```sh
mkdir -p out/lesson-tools/bin
git clone --no-checkout https://github.com/qnx/tools.git out/lesson-tools/tools
git -C out/lesson-tools/tools checkout --detach e385f1d0eb8697b2e5ea626c877553864a11deb0
export GOBIN="$PWD/out/lesson-tools/bin"
(cd out/lesson-tools/tools/claat && go install .)
python3 web/codelab.py out/lab-draft --claat "$GOBIN/claat"
```

The exporter checks the Markdown against the selected commit. It converts project links, adds front matter, exports HTML and checks the lesson steps. The default is a draft. Only set `--published YYYY-MM-DD` to the actual first publication date. The rendered HTML uses the upstream codelab runtime. For an offline exercise use the maintained Markdown and Python.

## Try the streaming ONNX example

[Proposed upstream note](aurchestra.md) · [Usage](onnx_stream/README.md) · [Original code](https://github.com/ooshyun/fine_grained_soundscape_control)

Prepare the model checkout, checkpoints and Python environments as described in [the build guide](../BUILD.md). The exporter needs the exact revision in `models/upstream` and the four trusted model directories. Run `make evaluation-inputs` to fetch the pinned 20-output baseline as well. Cache the pinned formatter once, then run the test without network access.

```sh
uvx ruff@0.17.7 --version
world/.venv/bin/python contributions/prepare.py out/contributions --test
```

The adapter comes from [the same implementation used by Earshot](../models/common.py). Formatting must preserve its Python syntax tree. The patch adds a three-file example. The test applies it in a clean temporary archive of the upstream revision and checks each model against a full and a streaming reference. It deletes the generated graphs and leaves a JSON report with hashes, errors, signal-to-noise ratios and reset results. The [published record](../docs/evidence/field/onnx_example.json) describes this separate host experiment. For guest inference, follow the [QNX comparison](../docs/evidence/field/parity.json).

## Report the clock experiment

[Draft for qnx-hvf](hvf.md) · [Study protocol and source](../infra/hvf) · [Measured clocks](../docs/evidence/field/clocks)

The proposal describes a reproducible application workload and a question for the maintainer. It includes the failed intervals, processor cost and the difference between a late model and late output. The timing comparison alone cannot establish a universal clock setting.

The export command creates both draft notes with their links pinned to the local Earshot revision. Use `--release` to name another commit after verifying that its contents and measurements match the drafts.
