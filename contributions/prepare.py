"""Build two unsubmitted upstream packages. No network, writes to upstream or model redistribution."""

import argparse
import ast
import difflib
import hashlib
import json
import subprocess
import sys
import tarfile
from math import prod
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODELS = ROOT / "models"
UPSTREAM = MODELS / "upstream"
BASE = "135eaeb99834f92ff3afb6e58843f0f564ef2105"
MODELS_TESTED = ("small", "big", "big5", "big20")
RUFF = ["uvx", "--offline", "ruff@0.17.7"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def adapter():
    source = (MODELS / "common.py").read_text()
    parts = [
        ast.get_source_segment(source, node)
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
        and node.name in ("flatten", "rebuild", "StreamingStep")
    ]
    if len(parts) != 3:
        raise ValueError("Expected the three deployed adapter definitions")
    head = '"""Stateful single-hop adapter for the 256-point TFGridNet models."""\n\n'
    head += "import numpy as np\nimport torch\nfrom torch import nn\n\n"
    # Formatting only. Compare the abstract syntax before using it in the patch.
    text = head + "\n\n".join(parts)
    formatted = subprocess.check_output(
        [*RUFF, "format", "--isolated", "--stdin-filename", "adapter.py", "-"],
        input=text,
        text=True,
    )
    if ast.dump(ast.parse(text)) != ast.dump(ast.parse(formatted)):
        raise ValueError("Formatting changed adapter semantics")
    return formatted


def write_patch(patch):
    files = {
        "adapter.py": adapter(),
        "export.py": (HERE / "onnx_stream/export.py").read_text(),
        "README.md": (HERE / "onnx_stream/README.md").read_text(),
    }
    chunks = []
    for name, content in files.items():
        target = "scripts/onnx_stream/" + name
        chunks.append(f"diff --git a/{target} b/{target}\nnew file mode 100644\n")
        chunks.extend(
            difflib.unified_diff(
                [], content.splitlines(True), "/dev/null", "b/" + target
            )
        )
    patch.write_text("".join(chunks))


def test_patch(patch, dest, execute):
    with TemporaryDirectory(prefix="earshot-export-") as item:
        work = Path(item)
        # Read the exact published revision, excluding local changes and untracked files.
        with (work / "source.tar").open("wb") as stream:
            subprocess.run(
                ["git", "archive", BASE], cwd=UPSTREAM, stdout=stream, check=True
            )
        with tarfile.open(work / "source.tar") as archive:
            archive.extractall(work, filter="data")
        subprocess.run(["git", "apply", "--check", patch], cwd=work, check=True)
        subprocess.run(["git", "apply", patch], cwd=work, check=True)
        subprocess.run([*RUFF, "check", "scripts/onnx_stream"], cwd=work, check=True)
        print("PASS clean patch and upstream lint against", BASE, flush=True)
        if not execute:
            return
        results = {}
        pins = json.loads((MODELS / "app_inputs.json").read_text())
        for name in MODELS_TESTED:
            out = work / f"{name}.onnx"
            checkpoint = "best" if name == "big20" else "last"
            checkpoint_file = f"{name}/checkpoints/{checkpoint}.pt"
            for filename in (checkpoint_file, f"{name}/config.json"):
                assert sha(MODELS / "downloads" / filename) == pins[filename], filename
            subprocess.run(
                [
                    MODELS / ".venv/bin/python",
                    "-Es",
                    "-m",
                    "scripts.onnx_stream.export",
                    MODELS / "downloads" / name,
                    out,
                    "--checkpoint",
                    checkpoint,
                    "--blocks",
                    "500",
                ],
                cwd=work,
                check=True,
            )
            report = json.loads(out.with_suffix(".json").read_text())
            assert report["reset_matches"] and report["steps_including_flush"] == 501
            assert report["samples_per_ear"] == 47983
            assert report["graph_sha256"] == sha(out)
            report["checkpoint"] = checkpoint
            assert report["checkpoint_sha256"] == pins[checkpoint_file]
            assert report["config_sha256"] == pins[f"{name}/config.json"]
            report["state_floats"] = sum(
                prod(shape)
                for k, shape in report.pop("inputs").items()
                if k not in ("audio", "embedding")
            )
            results[name] = report
        summary = {
            "upstream": BASE,
            "patch_sha256": sha(patch),
            "source_sha256": {
                p.relative_to(ROOT).as_posix(): sha(p)
                for p in (
                    MODELS / "common.py",
                    HERE / "prepare.py",
                    HERE / "onnx_stream/export.py",
                    HERE / "onnx_stream/README.md",
                )
            },
            "cases": results,
        }
        (dest / "verification.json").write_text(json.dumps(summary, indent=2) + "\n")
        print("PASS all four exports. Binary test outputs discarded.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run the full 501-step comparison on all four models",
    )
    parser.add_argument(
        "--release", default="HEAD", help="Local Earshot commit to use in links"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 11, 4):
        raise SystemExit("Python 3.11.4+ with tar extraction filters required")
    sha1 = subprocess.check_output(
        [
            "git",
            "rev-parse",
            "--verify",
            "--end-of-options",
            args.release + "^{commit}",
        ],
        cwd=ROOT,
        text=True,
    ).strip()
    dest = args.destination.resolve()
    dest.mkdir(exist_ok=True, parents=True)
    patch = dest / "tfgridnet-onnx.patch"
    write_patch(patch)
    test_patch(patch, dest, args.test)
    for name in ("hvf", "aurchestra"):
        src = (HERE / f"{name}.md").read_text()
        (dest / f"{name}.md").write_text(src.replace("EARSHOT_REVISION", sha1))


if __name__ == "__main__":
    main()
