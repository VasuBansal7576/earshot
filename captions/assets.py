"""Fetch and verify the optional local dependencies. No QNX access or audio."""

import argparse
import hashlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out/captions"
VENDOR = OUT / "vendor"
WEIGHTS = OUT / "ggml-tiny.en.bin"
TAG = "v1.9.6"
HEAD = "96ec4d9823e9d0211944172da35f9f29134af990"
TREE = "bf31a3c3535eea85fef3bb7e5b4fee55132dc1c3"
MODEL = "5359861c739e955e79d9a303bcbc70fb988958b1"
SIZE = 77704715
HASH = "921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def weights(path=WEIGHTS):
    if path.resolve() != path or not path.is_file() or path.stat().st_size != SIZE:
        raise ValueError("Expected the pinned tiny English model")
    data = path.read_bytes()
    if digest(data) != HASH:
        raise ValueError("Model digest differs")
    return data


def verify(path):
    def git(*args):
        return subprocess.check_output(["git", "-C", path, *args], text=True).strip()

    if (
        path.resolve() != path
        or not path.is_dir()
        or git("rev-parse", "HEAD") != HEAD
        or git("rev-parse", "HEAD^{tree}") != TREE
        or git("status", "--porcelain", "--ignored", "--untracked-files=all")
    ):
        raise ValueError("Expected unmodified upstream whisper.cpp")


def prepare(fetch):
    if OUT.resolve() != OUT:
        raise ValueError("Expected a local output directory")
    OUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT) as folder:
        base = Path(folder)
        if fetch and not VENDOR.exists():
            src = base / "vendor"
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--quiet",
                    "--branch",
                    TAG,
                    "--depth",
                    "1",
                    "https://github.com/ggml-org/whisper.cpp.git",
                    src,
                ],
                check=True,
            )
            verify(src)
            src.rename(VENDOR)
        verify(VENDOR)
        if fetch and not WEIGHTS.exists():
            model = base / "weights"
            subprocess.run(
                [
                    "curl",
                    "-q",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--proto-redir",
                    "=https",
                    "--retry",
                    "2",
                    "--max-time",
                    "180",
                    "--max-filesize",
                    str(SIZE),
                    "-o",
                    model,
                    f"https://huggingface.co/ggerganov/whisper.cpp/resolve/{MODEL}/{WEIGHTS.name}",
                ],
                check=True,
            )
            weights(model)
            model.rename(WEIGHTS)
        weights()
    print("Verified whisper.cpp", TAG, HEAD, "tiny.en", HASH)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--verify", action="store_true")
    prepare(p.parse_args().fetch)
