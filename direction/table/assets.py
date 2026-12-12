"""Build the three isolated examples and the five measured ear responses used by the table."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "world/assets"
DEST = ROOT / "site/listen/table"
READERS = ("260-123288-0011", "8555-284447-0015", "7176-92135-0043")
ANGLES = (-80, -40, 0, 40, 80)
N = 96_000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, indent=2, allow_nan=False) + "\n").encode()


def install(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Preserving existing file {path.name}, contents differ")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as dest:
        dest.write(data)


def build():
    sys.path.insert(0, str(ROOT))
    from world.spatial import CipicHRTF

    bank = SOURCE / "cipic"
    source = bank / "hrir_021.mat"
    head = CipicHRTF.load(source)
    filters = np.array([head.get_hrir(a, 0) for a in ANGLES], dtype="<f4")
    assert filters.shape == (5, 2, 73) and np.isfinite(filters).all()
    # Check the physical left/right convention before using the diagram.
    for i, side in [(0, 0), (1, 0), (3, 1), (4, 1)]:
        assert np.argmax(abs(filters[i, side])) < np.argmax(abs(filters[i, 1 - side]))
        assert np.linalg.norm(filters[i, side]) > np.linalg.norm(filters[i, 1 - side])
    data = {
        "version": 1,
        "samples": N,
        "rate": 16000,
        "copyright": (bank / "read_me.txt").read_bytes().decode("latin1").replace("\r\n", "\n"),
        "head": {"file": source.name, "sha256": sha(source.read_bytes()), "angles": list(ANGLES)},
        "ir": filters.tolist(),
        "speech": "LibriSpeech test-clean by Vassil Panayotov et al., from LibriVox. CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. https://www.openslr.org/12/. The first six seconds, decoded to signed little-endian PCM16.",
        "readers": [],
        "model": sha((DEST.parent / "front.wasm").read_bytes()),
    }
    for i, key in enumerate(READERS):
        talker, chapter, _ = key.split("-")
        file = SOURCE / "librispeech/LibriSpeech/test-clean" / talker / chapter / (key + ".flac")
        samples, sr = sf.read(file, frames=N, dtype="int16")
        assert sr == 16000 and samples.shape == (N,) and np.any(samples)
        raw = samples.astype("<i2").tobytes()
        install(DEST / f"{i}.pcm", raw)
        data["readers"].append(
            {"id": key, "file": f"{i}.pcm", "flac": sha(file.read_bytes()), "sha256": sha(raw)}
        )
    install(DEST / "inputs.json", encode(data))
    verify()


def verify():
    meta = json.loads((DEST / "inputs.json").read_bytes())
    assert (meta["version"], meta["rate"], meta["samples"]) == (1, 16_000, N)
    assert meta["model"] == sha((DEST.parent / "front.wasm").read_bytes())
    assert meta["head"]["angles"] == list(ANGLES)
    assert "University of California" in meta["copyright"] and "CC BY 4.0" in meta["speech"]
    assert [x["id"] for x in meta["readers"]] == list(READERS)
    assert np.array(meta["ir"]).shape == (5, 2, 73)
    for i, row in enumerate(meta["readers"]):
        assert row["file"] == f"{i}.pcm"
        raw = (DEST / row["file"]).read_bytes()
        assert len(raw) == N * 2 and sha(raw) == row["sha256"]
    return meta


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--check", action="store_true")
    if not __debug__:
        p.error("Please run with assertions enabled.")
    if p.parse_args().build:
        build()
    verify()
    print(
        "Three original readings, 288,000 samples, five measured pairs of ear responses, fixed browser filter."
    )
