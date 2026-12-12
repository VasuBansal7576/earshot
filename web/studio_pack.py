"""Store the existing Studio stereo pair and 20 estimates losslessly, in channel order."""

import argparse
import hashlib
import io
import json
import re
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "site/audio/studio"
RECORD = ROOT / "docs/evidence/full/studio.json"
N = 96_000
COUNT = 22 * N


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def pack(source, scores, target):
    target.mkdir(parents=True, exist_ok=True)
    manifest = {}
    if len(scores) != 30:
        raise ValueError("Expected 30 recordings")
    with tempfile.TemporaryDirectory(dir=target) as work:
        base = Path(work)
        for name, row in scores.items():
            if not re.fullmatch("[a-z0-9_]+", name) or row["frames"] != N:
                raise ValueError("Unexpected Studio entry")
            raw = (source / (name + ".pcm")).read_bytes()
            if len(raw) != COUNT * 2 or sha(raw) != row["sha256"]:
                raise ValueError(f"Guest recording differs from its record for {name}")
            # One mono stream avoids browser channel-layout limits and remixing.
            # Every 96,000 samples the next channel begins with its original scale.
            path = base / (name + ".flac")
            sf.write(
                path, np.frombuffer(raw, dtype="<i2"), 16_000, subtype="PCM_16", compression_level=0.7
            )
            manifest[name] = dict(
                frames=N,
                scale=row["scale"],
                pcm=row["sha256"],
                bytes=path.stat().st_size,
                flac=sha(path.read_bytes()),
            )
        (base / "index.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
        verify(scores, base)
        for name in manifest:
            path = base / (name + ".flac")
            path.replace(target / path.name)
        (base / "index.json").replace(target / "index.json")


def verify(scores, base):
    manifest = json.loads((base / "index.json").read_text())
    assert len(manifest) == 30 and scores.keys() == manifest.keys()
    assert {p.stem for p in base.glob("*.flac")} == scores.keys()
    size = 0
    for name, row in scores.items():
        assert re.fullmatch("[a-z0-9_]+", name)
        blob = (base / (name + ".flac")).read_bytes()
        size += len(blob)
        with sf.SoundFile(io.BytesIO(blob)) as clip:
            assert clip.format == "FLAC" and clip.subtype == "PCM_16"
            assert clip.samplerate == 16_000 and clip.channels == 1 and len(clip) == COUNT
            audio = clip.read(dtype="int16")
        assert sha(audio.astype("<i2", copy=False).tobytes()) == row["sha256"]
        assert row["frames"] == N and 0 < row["scale"] <= 0.001
        assert manifest[name] == dict(
            frames=N, scale=row["scale"], pcm=row["sha256"], bytes=len(blob), flac=sha(blob)
        )
    inputs = len(manifest) * COUNT * 2
    print(
        f"PASS {inputs // 2:,} Studio samples. {inputs:,} → {size:,} bytes ({100 * (1 - size / inputs):.1f}% smaller)."
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--from-pcm", type=Path, help="Folder containing raw Studio captures")
    mode.add_argument("--check", action="store_true")
    p.add_argument("--record", type=Path, default=RECORD)
    p.add_argument("--target", type=Path, default=PACK)
    args = p.parse_args()
    scores = json.loads(args.record.read_text())
    if args.check:
        verify(scores, args.target)
    else:
        pack(args.from_pcm, scores, args.target)


if __name__ == "__main__":
    main()
