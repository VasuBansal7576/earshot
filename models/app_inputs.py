"""Prepare only the versioned checkpoints used by the app or the class experiment."""

import argparse
import hashlib
import json
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from fetch import MODELS, REV

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "downloads"
MINI = "BinauralCuratedDataset_mini"
DATA = "https://huggingface.co/datasets/ooshyun/fine-grained-soundscape/resolve/5e2e67ca0d22193d5a80c0ff10acd7411933eb2d/"
ARCHIVE = "4ba79a8cd4174cfe978465988863a02d168051add80b092c8e64e2dc44d9649d"
MODEL = f"https://huggingface.co/ooshyun/fine_grained_soundscape_control/resolve/{REV}/"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def fetch(url, path, expected, offline):
    if path.exists():
        if digest(path) != expected:
            raise ValueError(f"Existing file differs from the recorded input. Preserved {path}")
        return
    if offline:
        raise FileNotFoundError(path)
    print("Fetching", path.relative_to(ROOT), flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / path.name
        with urllib.request.urlopen(url, timeout=120) as response, tmp.open("xb") as out:
            shutil.copyfileobj(response, out)
        if digest(tmp) != expected:
            raise ValueError(f"Unexpected SHA-256 for {url}")
        tmp.rename(path)


def quality(offline):
    archive = CACHE / "quality/mini.tar.gz"
    fetch(DATA + MINI + ".tar.gz", archive, ARCHIVE, offline)
    dest = archive.parent / MINI
    if not dest.exists() and not offline:
        with tempfile.TemporaryDirectory(dir=archive.parent) as folder:
            with tarfile.open(archive) as bundle:
                bundle.extractall(folder, filter="data")
            (Path(folder) / MINI).rename(dest)
    for path in (
        "hrtf/CIPIC/test_hrtf.txt",
        "scaper_fmt/test",
        "bg_scaper_fmt/test",
        "noise_scaper_fmt/test",
    ):
        if not (dest / path).exists():
            raise FileNotFoundError(dest / path)


def prepare(evaluation, offline):
    hashes = json.loads((ROOT / "app_inputs.json").read_text())
    for name, sha in hashes.items():
        model, file = name.split("/", 1)
        if model == "big20" and not evaluation:
            continue
        fetch(MODEL + MODELS[model] + "/" + file, CACHE / name, sha, offline)
    if evaluation:
        quality(offline)
    print(
        "Verified the four deployment checkpoints and configurations"
        + (" plus the 20-output baseline and mini archive." if evaluation else ".")
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evaluation", action="store_true")
    p.add_argument("--check", action="store_true", help="local files only")
    args = p.parse_args()
    prepare(args.evaluation, args.check)
